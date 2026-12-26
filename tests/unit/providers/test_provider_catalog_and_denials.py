"""HC-SDK-001..011: provider records stay disabled or held, and every access path denies.

These tests prove the *disabled* behaviour required while external prerequisites are missing. They are
not evidence of a working provider integration.
"""

import pytest

from koras_health_connect.abstractions.adapter import (
    AdapterDescriptor,
    Capability,
    ProviderAdapter,
    SourceKind,
)
from koras_health_connect.abstractions.contracts import DataCategory, Destination, Operation, Purpose
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.config import SDKConfig, SdkMode
from koras_health_connect.core.errors import ConfigurationError, PolicyDeniedError
from koras_health_connect.privacy.ai_disclosure import AIDisclosureGate
from koras_health_connect.privacy.consent import HmacGrantVerifier
from koras_health_connect.privacy.engine import DenyReason
from koras_health_connect.privacy.source_policy import PolicyRegistry, SourcePolicy, SourceStatus
from koras_health_connect.providers.catalog import (
    BY_FEATURE,
    CATALOG,
    AccessModel,
    CatalogStatus,
    activation_requirements,
)
from tests.support.factories import ctx, grant, make_engine

CLOUD = {
    "HC-SDK-001": "garmin",
    "HC-SDK-005": "fitbit",
    "HC-SDK-006": "whoop",
    "HC-SDK-008": "polar",
    "HC-SDK-009": "coros",
    "HC-SDK-011": "suunto",
}
HELD = {"HC-SDK-002": "strava", "HC-SDK-007": "oura"}
NATIVE = {"HC-SDK-003": "apple_healthkit", "HC-SDK-004": "android_health_connect", "HC-SDK-010": "samsung_health"}
ALL = {**CLOUD, **HELD, **NATIVE}
#: Still waiting for a test on a physical device. Health Connect passed one, and still needs approval.
UNTESTED_ON_DEVICE = {"HC-SDK-003", "HC-SDK-010"}


def p(mapping):
    return [pytest.param(fid, src, marks=pytest.mark.feature(fid), id=fid) for fid, src in mapping.items()]


class NetAdapter(ProviderAdapter):
    def __init__(self, source):
        self._d = AdapterDescriptor(
            adapter_id=f"{source.replace('_', '-')}.x",
            source_id=source,
            source_kind=SourceKind.PROVIDER,
            adapter_version="0",
            requires_network=True,
            capabilities=(Capability(category=DataCategory.ACTIVITY),),
        )

    @property
    def descriptor(self):
        return self._d

    def _read_page(self, request, cancel):  # pragma: no cover - must never be reached
        raise AssertionError("provider read reached")


def test_catalog_covers_all_eleven_features():
    assert {e.feature_id for e in CATALOG} == set(ALL) and len(CATALOG) == 11


@pytest.mark.parametrize(("fid", "src"), p(ALL))
def test_catalog_status_and_documented_prerequisites(fid, src):
    e = BY_FEATURE[fid]
    assert e.source_id == src and e.prerequisites and e.documentation[0].startswith("https://")
    expected = (
        CatalogStatus.POLICY_HOLD
        if fid in HELD
        else (
            CatalogStatus.BLOCKED_ENVIRONMENT
            if fid in UNTESTED_ON_DEVICE
            else CatalogStatus.BLOCKED_EXTERNAL_PERMISSION
        )
    )
    assert e.status is expected and activation_requirements(src)
    if fid in NATIVE:
        assert e.access_model is AccessModel.NATIVE_ON_DEVICE


@pytest.mark.parametrize(("fid", "src"), p(ALL))
def test_policy_denies_even_with_consent_and_ai_disclosure_denied(fid, src):
    engine, *_ = make_engine(grant(source=src))
    d = engine.decide(ctx(source=src), Operation.READ, [DataCategory.ACTIVITY])
    reason = DenyReason.SOURCE_POLICY_HOLD if fid in HELD else DenyReason.SOURCE_DISABLED
    assert not d.allowed and d.reasons == (reason,)
    ai = AIDisclosureGate(engine).evaluate(
        ctx(source=src, purpose=Purpose.AI_DISCLOSURE, destination=Destination.AI_ASSISTANT), []
    )
    assert not ai.allowed


@pytest.mark.parametrize(("fid", "src"), p({**CLOUD, **NATIVE}))
def test_registration_without_approval_stays_candidate_and_reads_fail_closed(fid, src):
    sdk, _ = HealthConnect.synthetic()
    entry = sdk.register_adapter(NetAdapter(src))
    assert entry.state.value == "candidate" and entry.reason == "source_disabled"
    with pytest.raises(PolicyDeniedError):
        sdk.registry.get(src)


@pytest.mark.parametrize(("fid", "src"), p(HELD))
def test_held_providers_refused_on_every_path(fid, src):
    sdk, _ = HealthConnect.synthetic()
    with pytest.raises(PolicyDeniedError):
        sdk.register_adapter(NetAdapter(src))
    with pytest.raises(PolicyDeniedError):
        PolicyRegistry().register(
            SourcePolicy(source_id=f"{src}_mirror", policy_version="x", status=SourceStatus.POLICY_HOLD)
        )
    with pytest.raises(ValueError):
        SourcePolicy(source_id=src, policy_version="x", status=SourceStatus.APPROVED, approval_evidence_ref="claimed")
    with pytest.raises(ConfigurationError):
        SDKConfig.load(mode="production", allow_network=True, enabled_live_providers=[src])
    with pytest.raises(PolicyDeniedError):
        PolicyRegistry().register(SourcePolicy(source_id=src, policy_version="y", status=SourceStatus.POLICY_HOLD))


@pytest.mark.parametrize(("fid", "src"), p(CLOUD))
def test_no_provider_specific_endpoint_mapping_ships_and_no_network(fid, src):
    import koras_health_connect.providers.approved_providers as approved

    names = {m for m in dir(approved) if not m.startswith("_")}
    assert src not in names

    # an operator cannot enable it by configuration alone: the baseline policy is DISABLED without evidence
    class ConsumerStore:
        def grants_for(self, *a):
            return []

        def get(self, *a):
            return None

        def put(self, *a):
            return None

        def revoke(self, *a):
            return None

    cfg = SDKConfig(
        mode=SdkMode.PRODUCTION, allow_network=True, enabled_live_providers=frozenset({src}), audit_required=False
    )
    sdk = HealthConnect(cfg, grant_verifier=HmacGrantVerifier(b"k" * 32, ["i"]), consent_store=ConsumerStore())
    assert sdk.register_adapter(NetAdapter(src)).state.value == "candidate"
