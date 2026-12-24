"""Regression tests for the independent W1 review findings (#2-#11)."""

from datetime import timedelta

import pytest

from koras_health_connect.abstractions.adapter import (
    AdapterDescriptor,
    Capability,
    ProviderAdapter,
    SourceKind,
    SyncPage,
)
from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose, RecordScope
from koras_health_connect.core.errors import ConfigurationError, IntegrityError, PolicyDeniedError
from koras_health_connect.models import ActivityRecord, ProviderMetric, measure
from koras_health_connect.privacy.audit import AuditLogger
from koras_health_connect.privacy.isolation import scoped_record_id
from koras_health_connect.privacy.portability import ExportFormat
from koras_health_connect.privacy.revocation import RevocationCoordinator
from koras_health_connect.privacy.source_policy import PolicyRegistry, SourcePolicy, SourceStatus, is_held
from tests.support.factories import T0, ctx, grant, make_engine, synthetic_sdk
from tests.support.records import envelope

AI = {"purpose": Purpose.AI_DISCLOSURE, "destination": Destination.AI_ASSISTANT}
EXP = {"purpose": Purpose.EXPORT, "destination": Destination.USER_EXPORT}


@pytest.mark.feature("HC-SDK-077", "HC-SDK-075", "HC-SDK-081")
def test_expired_records_not_disclosed_to_ai_or_exported():
    sdk, *_ = synthetic_sdk()
    sdk.policies.restrict("synthetic", retention_max_age_days={DataCategory.ACTIVITY: 1})
    old = ActivityRecord(**envelope("old", distance=measure(5, "km")))  # ingested at T0
    sdk.clock.advance(days=10)
    d = sdk.ai.evaluate(ctx(**AI), [old])
    assert not d.allowed and d.per_record[0].reasons == ("retention_expired",)
    e = sdk.exporter.export(ctx(**EXP), [old], ExportFormat.JSON)
    assert e.exported == 0 and "retention_expired" in e.denied_reasons


@pytest.mark.feature("HC-SDK-080", "HC-SDK-075", "HC-SDK-081")
def test_ai_disclosure_and_export_are_audited_and_blocked_without_sink():
    sdk, *_ = synthetic_sdk()
    rec = ActivityRecord(**envelope("a", distance=measure(5, "km")))
    sdk.ai.evaluate(ctx(**AI), [rec])
    sdk.exporter.export(ctx(**EXP), [rec], ExportFormat.JSON)
    actions = [e.action.value for e in sdk.audit._sink.events()]  # type: ignore[union-attr]
    assert "ai_disclosure" in actions and "export" in actions

    class Down:
        def append(self, e):
            raise OSError("down")

    sdk.ai._audit = AuditLogger(Down())
    with pytest.raises(PolicyDeniedError) as ei:
        sdk.ai.evaluate(ctx(**AI), [rec])
    assert ei.value.code == "HC-POL-005"


class ExtAdapter(ProviderAdapter):
    @property
    def descriptor(self):
        return AdapterDescriptor(
            adapter_id="ext.adapter",
            source_id="synthetic",
            source_kind=SourceKind.SYNTHETIC,
            adapter_version="1",
            capabilities=(
                Capability(category=DataCategory.ACTIVITY),
                Capability(category=DataCategory.PROVIDER_EXTENSION),
            ),
        )

    namespace = "vendor.raw_ecg_flag"

    def _read_page(self, request, cancel):
        scope = request.context.scope
        rec = ActivityRecord(
            **envelope("x", scope=scope, extensions=(ProviderMetric(namespace=self.namespace, text_value="1"),))
        )
        return SyncPage(records=(rec,), complete=True)


@pytest.mark.feature("HC-SDK-070", "HC-SDK-083")
def test_unauthorized_or_unapproved_extensions_rejected_at_read_boundary():
    from koras_health_connect.abstractions.adapter import ReadQuery

    sdk, *_ = synthetic_sdk(adapter=ExtAdapter())
    with pytest.raises(IntegrityError):
        sdk.read_page(ctx(), ReadQuery(categories=frozenset({DataCategory.ACTIVITY})))
    with pytest.raises(IntegrityError):  # category authorized, namespace not approved by policy
        sdk.read_page(ctx(), ReadQuery(categories=frozenset({DataCategory.ACTIVITY, DataCategory.PROVIDER_EXTENSION})))
    ExtAdapter.namespace = "synthetic.effort_label"
    try:
        page = sdk.read_page(
            ctx(), ReadQuery(categories=frozenset({DataCategory.ACTIVITY, DataCategory.PROVIDER_EXTENSION}))
        )
        assert page.records[0].extensions[0].namespace == "synthetic.effort_label"
    finally:
        ExtAdapter.namespace = "vendor.raw_ecg_flag"


@pytest.mark.feature("HC-SDK-079")
def test_revocation_works_with_protocol_only_store():
    _, inner, clock = make_engine(grant())

    class ProtocolStore:  # implements exactly the documented ConsentStore protocol
        def grants_for(self, t, s, src):
            return inner.grants_for(t, s, src)

        def get(self, t, s, gid):
            return inner.get(t, s, gid)

        def put(self, g):
            inner.put(g)

        def revoke(self, t, s, gid, at):
            return inner.revoke(t, s, gid, at)

    result = RevocationCoordinator(ProtocolStore(), clock).revoke("tenant-a", "subject-1", "g1")
    assert len(result.cleanup_tasks) == 2 and inner.get("tenant-a", "subject-1", "g1").revoked_at is not None


@pytest.mark.feature("HC-SDK-002", "HC-SDK-007", "HC-SDK-074")
@pytest.mark.parametrize("sid", ["strava.api", "oura_v2", "strava-mirror", "Oura"])
def test_held_source_families_refused(sid):
    assert is_held(sid)
    if sid.islower():
        with pytest.raises((PolicyDeniedError, ValueError)):
            PolicyRegistry().register(SourcePolicy(source_id=sid, policy_version="x", status=SourceStatus.TEST_ONLY))
    assert is_held("stravaganza") and not is_held("polar")  # prefix match: false positives only deny access


class Overrider(ExtAdapter):
    def read_page(self, request, cancel=None):  # bypasses SDK checks
        return self._read_page(request, cancel)


@pytest.mark.feature("HC-SDK-087", "HC-SDK-092")
def test_adapters_overriding_enforcement_are_refused():
    from koras_health_connect.core.client import HealthConnect
    from koras_health_connect.testing.contract import run_contract_suite

    sdk, _ = HealthConnect.synthetic()
    with pytest.raises(ConfigurationError):
        sdk.register_adapter(Overrider())
    assert not run_contract_suite(Overrider).passed


@pytest.mark.feature("HC-SDK-092")
def test_contract_suite_foreign_seal_and_expiry_checks_are_real():
    from koras_health_connect.providers.synthetic import SyntheticProviderAdapter
    from koras_health_connect.testing.contract import run_contract_suite

    report = run_contract_suite(lambda: SyntheticProviderAdapter(days=3))
    checks = {c.name: c for c in report.checks}
    assert checks["deny.foreign_engine_seal"].passed and "harness" not in checks["deny.foreign_engine_seal"].detail
    assert checks["deny.expired_decision"].passed


@pytest.mark.feature("HC-SDK-081")
def test_third_party_export_carries_attribution_only():
    import json

    reg = PolicyRegistry()
    base = reg.get("synthetic")
    engine, *_ = make_engine(
        grant(), registry=PolicyRegistry([base.validated_copy(redistribution_allowed=True, policy_version="redis")])
    )
    from koras_health_connect.privacy.portability import Exporter

    out = Exporter(engine).export(
        ctx(purpose=Purpose.EXPORT, destination=Destination.THIRD_PARTY),
        [ActivityRecord(**envelope("a"))],
        ExportFormat.JSON,
    )
    prov = json.loads(out.content)["records"][0]["provenance"]
    assert prov == {"source_id": "synthetic"}


@pytest.mark.feature("HC-SDK-071")
def test_record_ids_injective_across_part_boundaries():
    s = RecordScope(tenant_id="t", subject_id="s")
    assert scoped_record_id(s, "ns", "a\x1fb", "c") != scoped_record_id(s, "ns", "a", "b\x1fc")
    assert scoped_record_id(s, "ns\x1fa", "b") != scoped_record_id(s, "ns", "a\x1fb")


@pytest.mark.feature("HC-SDK-083")
def test_network_adapter_read_requires_live_decision():
    from koras_health_connect.abstractions.adapter import ReadQuery, authorize_read
    from koras_health_connect.abstractions.contracts import Operation

    engine, *_ = make_engine(grant())
    d = engine.decide(ctx(), Operation.READ, [DataCategory.ACTIVITY])
    assert not engine.verify(d, ctx(), operation=Operation.READ, live_access=True)
    with pytest.raises(PolicyDeniedError):
        authorize_read(
            engine, d, ctx(), ReadQuery(categories=frozenset({DataCategory.ACTIVITY})), "x.y", live_access=True
        )
    _ = T0 + timedelta(0)
