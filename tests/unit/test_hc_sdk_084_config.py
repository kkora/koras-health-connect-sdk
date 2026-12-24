import pytest
from pydantic import ValidationError

from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.config import FileLimits, SDKConfig, SdkMode
from koras_health_connect.core.errors import ConfigurationError
from koras_health_connect.privacy.audit import InMemoryAuditSink
from koras_health_connect.privacy.consent import HmacGrantVerifier, InMemoryConsentStore
from koras_health_connect.privacy.encryption import AesGcmVault, InMemoryTestVault

pytestmark = pytest.mark.feature("HC-SDK-084")
V = HmacGrantVerifier(b"v" * 32, ["issuer"])


def test_safe_defaults():
    c = SDKConfig()
    assert c.mode is SdkMode.OFFLINE and not c.allow_network and not c.enabled_live_providers
    assert not c.telemetry_enabled and c.audit_required and c.allow_test_only_sources
    with pytest.raises(ValidationError):
        c.allow_network = True  # type: ignore[misc]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"allow_network": True},
        {"enabled_live_providers": ["garmin"]},
        {"mode": "production", "allow_network": True, "enabled_live_providers": ["strava"]},
        {"decision_ttl_seconds": 0},
        {"file_limits": {"max_bytes": 0}},
        {"unknown": 1},
        {"mode": "turbo"},
    ],
)
def test_invalid_configuration_fails_without_values(kwargs):
    with pytest.raises(ConfigurationError) as ei:
        SDKConfig.load(**kwargs)
    assert "strava" not in str(ei.value.to_dict()) or "fields" in ei.value.details


def test_zero_network_initialization_and_independent_instances():
    a, va = HealthConnect.synthetic()
    b, vb = HealthConnect.synthetic()
    assert a.engine is not b.engine and a.consent_store is not b.consent_store and va is not vb
    assert "mode='synthetic'" in repr(a)


def test_verifier_required_and_production_requirements():
    with pytest.raises(ConfigurationError):
        HealthConnect(grant_verifier=None)  # type: ignore[arg-type]
    prod = SDKConfig(mode=SdkMode.PRODUCTION)
    with pytest.raises(ConfigurationError):
        HealthConnect(prod, grant_verifier=V)
    with pytest.raises(ConfigurationError):
        HealthConnect(prod, grant_verifier=V, consent_store=InMemoryConsentStore(), audit_sink=InMemoryAuditSink())

    class Store:  # consumer-provided store (not the in-memory reference class)
        def grants_for(self, *a):
            return []

        def put(self, g):
            pass

        def revoke(self, *a):
            return None

    class Sink:
        def append(self, e):
            pass

    sdk = HealthConnect(prod, grant_verifier=V, consent_store=Store(), audit_sink=Sink())
    assert not sdk.engine._allow_test_only
    with pytest.raises(ConfigurationError):
        HealthConnect(prod, grant_verifier=V, consent_store=Store(), audit_sink=Sink(), vault=InMemoryTestVault())
    HealthConnect(
        prod, grant_verifier=V, consent_store=Store(), audit_sink=Sink(), vault=AesGcmVault(AesGcmVault.generate_key())
    )


def test_live_provider_opt_in_is_explicit():
    c = SDKConfig(mode=SdkMode.PRODUCTION, allow_network=True, enabled_live_providers=frozenset({"polar"}))
    assert c.production and "polar" in c.enabled_live_providers
    assert FileLimits().max_bytes == 64 * 1024 * 1024
