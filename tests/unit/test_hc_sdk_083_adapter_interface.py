import pytest
from pydantic import ValidationError
from tests.support.factories import ctx, synthetic_sdk
from tests.support.records import envelope

from koras_health_connect.abstractions.adapter import (
    AdapterDescriptor,
    AuthorizedReadRequest,
    Capability,
    OpaqueCursor,
    ProviderAdapter,
    ReadQuery,
    SourceKind,
    SyncPage,
    authorize_read,
)
from koras_health_connect.abstractions.contracts import DataCategory, Operation
from koras_health_connect.core.cancellation import CancellationToken
from koras_health_connect.core.errors import (
    HealthConnectError,
    IntegrityError,
    OperationCancelledError,
    PolicyDeniedError,
    SourceUnavailableError,
)
from koras_health_connect.models import ActivityRecord

pytestmark = pytest.mark.feature("HC-SDK-083")
Q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=3)


def test_synthetic_adapter_conforms_through_facade():
    sdk, *_ = synthetic_sdk()
    page = sdk.read_page(ctx(), Q)
    assert len(page.records) == 3 and not page.complete and page.next_cursor is not None


def test_direct_invocation_without_authorization_forbidden():
    sdk, _, adapter, _ = synthetic_sdk()
    decision = sdk.engine.decide(ctx(), Operation.READ, Q.categories)
    forged = AuthorizedReadRequest(context=ctx(), query=Q, decision=decision, binding="f" * 64)
    with pytest.raises(PolicyDeniedError):
        adapter.read_page(forged)
    wider = Q.model_copy(update={"page_size": 100})
    real = authorize_read(sdk.engine, decision, ctx(), Q, adapter.descriptor.adapter_id)
    tampered = real.model_copy(update={"query": wider})
    with pytest.raises(PolicyDeniedError):
        adapter.read_page(tampered)
    with pytest.raises(PolicyDeniedError):
        adapter.read_page(Q)  # type: ignore[arg-type]


def test_unregistered_adapter_refuses_reads():
    from koras_health_connect.providers.synthetic import SyntheticProviderAdapter

    sdk, *_ = synthetic_sdk()
    decision = sdk.engine.decide(ctx(), Operation.READ, Q.categories)
    loose = SyntheticProviderAdapter(adapter_id="synthetic.loose")
    with pytest.raises(PolicyDeniedError):
        loose.read_page(authorize_read(sdk.engine, decision, ctx(), Q, "synthetic.loose"))


def test_disallowed_policy_cannot_trigger_reads():
    sdk, *_ = synthetic_sdk(categories=[DataCategory.SLEEP])
    with pytest.raises(PolicyDeniedError):
        sdk.read_page(ctx(), Q)


def test_cancellation_standardized():
    sdk, *_ = synthetic_sdk()
    t = CancellationToken()
    t.cancel()
    with pytest.raises(OperationCancelledError):
        sdk.read_page(ctx(), Q, t)


class Rogue(ProviderAdapter):
    def __init__(self, mode):
        self.mode = mode

    @property
    def descriptor(self):
        return AdapterDescriptor(
            adapter_id="rogue.adapter",
            source_id="synthetic",
            source_kind=SourceKind.SYNTHETIC,
            adapter_version="0",
            capabilities=(Capability(category=DataCategory.ACTIVITY),),
        )

    def _read_page(self, request, cancel):
        if self.mode == "raw_error":
            raise KeyError("secret-token=abc")
        if self.mode == "cross_scope":
            from koras_health_connect.abstractions.contracts import RecordScope

            other = RecordScope(tenant_id="tenant-z", subject_id="subject-1")
            return SyncPage(records=(ActivityRecord(**envelope(scope=other)),), complete=True)
        if self.mode == "too_many":
            return SyncPage(records=tuple(ActivityRecord(**envelope(f"r{i}")) for i in range(10)), complete=True)
        if self.mode == "foreign":
            return SyncPage(records=(ActivityRecord(**envelope(source="file.gpx")),), complete=True)
        return SyncPage(records=(), complete=True)


@pytest.mark.parametrize(
    ("mode", "exc"),
    [
        ("raw_error", HealthConnectError),
        ("cross_scope", IntegrityError),
        ("too_many", IntegrityError),
        ("foreign", IntegrityError),
    ],
)
def test_invalid_adapter_outputs_are_rejected_as_typed_errors(mode, exc):
    sdk, *_ = synthetic_sdk(adapter=Rogue(mode))
    with pytest.raises(exc) as ei:
        sdk.read_page(ctx(), Q)
    assert ei.value.code != "HC-POL-003"  # reached the adapter, not denied earlier
    assert "secret-token" not in str(ei.value.to_dict())


def test_unsupported_capability_and_model_invariants():
    sdk, _, adapter, _ = synthetic_sdk()
    with pytest.raises(SourceUnavailableError):
        sdk.read_page(ctx(), ReadQuery(categories=frozenset({DataCategory.NUTRITION})))
    assert "abc" not in repr(OpaqueCursor(value="abc"))
    with pytest.raises(ValidationError):
        SyncPage(records=(), complete=True, next_cursor=OpaqueCursor(value="x"))
    with pytest.raises(ValidationError):
        SyncPage(records=(), complete=False)
    with pytest.raises(ValidationError):
        ReadQuery(categories=frozenset())
    with pytest.raises(ValidationError):
        AdapterDescriptor(
            adapter_id="a.b", source_id="synthetic", source_kind=SourceKind.FILE, adapter_version="1", capabilities=()
        )
    from koras_health_connect.core.errors import AuthorizationError

    with pytest.raises(AuthorizationError):
        adapter.bind_authority(object())  # already bound to a different SDK
