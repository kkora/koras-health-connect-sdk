import pytest

from koras_health_connect.abstractions.adapter import (
    AdapterDescriptor,
    Capability,
    ProviderAdapter,
    SourceKind,
    SyncPage,
)
from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.config import SDKConfig, SdkMode
from koras_health_connect.core.errors import ConfigurationError, NotFoundError, PolicyDeniedError
from koras_health_connect.core.registry import AdapterState
from koras_health_connect.privacy.consent import HmacGrantVerifier
from koras_health_connect.privacy.source_policy import SourcePolicy, SourceStatus
from koras_health_connect.providers.synthetic import SyntheticProviderAdapter

pytestmark = pytest.mark.feature("HC-SDK-087")


class Simple(ProviderAdapter):
    def __init__(self, source="synthetic", adapter_id="simple.adapter", contract="1.0", network=False, page=500):
        self._d = AdapterDescriptor(
            adapter_id=adapter_id,
            source_id=source,
            source_kind=SourceKind.PROVIDER,
            adapter_version="1",
            contract_version=contract,
            requires_network=network,
            max_page_size=page,
            capabilities=(Capability(category=DataCategory.ACTIVITY),),
        )

    @property
    def descriptor(self):
        return self._d

    def _read_page(self, request, cancel):
        return SyncPage(records=(), complete=True)


def test_registration_states_and_fail_closed_lookup():
    sdk, _ = HealthConnect.synthetic()
    assert sdk.register_adapter(SyntheticProviderAdapter()).state is AdapterState.ENABLED
    garmin = sdk.register_adapter(Simple(source="garmin", adapter_id="garmin.adapter"))
    assert garmin.state is AdapterState.CANDIDATE and garmin.reason == "source_disabled"
    with pytest.raises(PolicyDeniedError):
        sdk.registry.get("garmin")
    with pytest.raises(NotFoundError):
        sdk.registry.get("polar")
    unknown = sdk.register_adapter(Simple(source="brand_new", adapter_id="new.adapter"))
    assert unknown.reason == "no_source_policy"
    assert [e.descriptor.source_id for e in sdk.adapters()] == ["brand_new", "garmin", "synthetic"]


def test_collisions_disabled_held_and_incompatible_rejected():
    sdk, _ = HealthConnect.synthetic()
    sdk.register_adapter(Simple())
    with pytest.raises(ConfigurationError):
        sdk.register_adapter(Simple(adapter_id="other.adapter"))  # same source
    with pytest.raises(ConfigurationError):
        sdk.register_adapter(Simple(source="file.gpx"))  # same adapter id
    with pytest.raises(PolicyDeniedError):
        sdk.register_adapter(Simple(source="oura", adapter_id="oura.adapter"))
    with pytest.raises(ConfigurationError):
        sdk.register_adapter(Simple(source="file.csv", adapter_id="csv.adapter", contract="2.0"))
    with pytest.raises(ConfigurationError):
        sdk.register_adapter(object())  # type: ignore[arg-type]


def test_network_adapters_stay_candidate_without_live_opt_in_and_registration_makes_no_calls():
    sdk, _ = HealthConnect.synthetic()
    approved = SourcePolicy(
        source_id="polar",
        policy_version="t",
        status=SourceStatus.APPROVED,
        approval_evidence_ref="test-only-evidence",
        allowed_categories={DataCategory.ACTIVITY},
        allowed_purposes={Purpose.SYNC},
        allowed_destinations={Destination.CONSUMER_STORAGE},
        live_access=True,
    )
    e = sdk.register_adapter(Simple(source="polar", adapter_id="polar.adapter", network=True), policy=approved)
    assert e.state is AdapterState.CANDIDATE and e.reason == "live_access_not_enabled"
    prod = SDKConfig(
        mode=SdkMode.PRODUCTION, allow_network=True, enabled_live_providers=frozenset({"polar"}), audit_required=False
    )

    class Store:
        def grants_for(self, *a):
            return []

        def put(self, g):
            pass

        def revoke(self, *a):
            return None

    live = HealthConnect(prod, grant_verifier=HmacGrantVerifier(b"x" * 32, ["i"]), consent_store=Store())
    e2 = live.register_adapter(Simple(source="polar", adapter_id="polar.adapter", network=True), policy=approved)
    assert e2.state is AdapterState.ENABLED


def test_incompatible_page_size_and_refresh_after_policy_change():
    sdk, _ = HealthConnect.synthetic()
    big = sdk.register_adapter(Simple(page=10_000))
    assert big.reason == "page_size_exceeds_config"
    sdk2, _ = HealthConnect.synthetic()
    sdk2.register_adapter(Simple(source="suunto", adapter_id="suunto.adapter"))
    sdk2.policies.register(
        SourcePolicy(
            source_id="suunto",
            policy_version="2",
            status=SourceStatus.APPROVED,
            approval_evidence_ref="e",
            allowed_categories={DataCategory.ACTIVITY},
            allowed_purposes={Purpose.SYNC},
            allowed_destinations={Destination.CONSUMER_STORAGE},
        )
    )
    assert sdk2.registry.refresh("suunto").state is AdapterState.ENABLED
    with pytest.raises(NotFoundError):
        sdk2.registry.refresh("absent")
