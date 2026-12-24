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
from koras_health_connect.core.errors import ConfigurationError, PolicyDeniedError
from koras_health_connect.core.extensions import register_extension
from koras_health_connect.core.registry import AdapterState
from koras_health_connect.privacy.source_policy import SourcePolicy, SourceStatus

pytestmark = pytest.mark.feature("HC-SDK-094")


class External(ProviderAdapter):
    """A third-party adapter shipped outside the SDK (synthetic data only)."""

    def __init__(self, source="acme_steps", contract="1.0", touch_network=False):
        self._d = AdapterDescriptor(
            adapter_id=f"{source}.adapter",
            source_id=source,
            source_kind=SourceKind.PROVIDER,
            adapter_version="1",
            contract_version=contract,
            capabilities=(Capability(category=DataCategory.ACTIVITY),),
        )
        if touch_network:
            import socket

            socket.getaddrinfo("example.com", 443)

    @property
    def descriptor(self):
        return self._d

    def _read_page(self, request, cancel):
        return SyncPage(records=(), complete=True)


def policy(source="acme_steps"):
    return SourcePolicy(
        source_id=source,
        policy_version="ext-1",
        status=SourceStatus.TEST_ONLY,
        allowed_categories={DataCategory.ACTIVITY},
        allowed_purposes={Purpose.SYNC},
        allowed_destinations={Destination.CONSUMER_STORAGE},
    )


def test_external_synthetic_adapter_registered_explicitly():
    sdk, _ = HealthConnect.synthetic()
    entry = register_extension(sdk, External, policy=policy())
    assert entry.state is AdapterState.ENABLED


def test_requires_policy_metadata_and_compatible_version():
    sdk, _ = HealthConnect.synthetic()
    with pytest.raises(ConfigurationError):
        register_extension(sdk, External)
    with pytest.raises(ConfigurationError):
        register_extension(sdk, lambda: External(contract="3.0"), policy=policy())
    with pytest.raises(ConfigurationError):
        register_extension(sdk, External, policy=policy("other_src"))


def test_duplicate_disabled_and_malicious_registrations_rejected():
    sdk, _ = HealthConnect.synthetic()
    register_extension(sdk, External, policy=policy())
    with pytest.raises(ConfigurationError):
        register_extension(sdk, External, policy=policy())
    with pytest.raises(PolicyDeniedError):
        register_extension(
            sdk,
            lambda: External(source="strava"),
            policy=SourcePolicy(source_id="strava", policy_version="x", status=SourceStatus.POLICY_HOLD),
        )
    with pytest.raises(ConfigurationError):
        register_extension(sdk, lambda: External(source="net_src", touch_network=True), policy=policy("net_src"))
    with pytest.raises(ConfigurationError):
        register_extension(sdk, object, policy=policy("obj_src"))  # type: ignore[arg-type,return-value]


def test_no_automatic_plugin_loading_in_sdk_source():
    from pathlib import Path

    src = Path(__file__).resolve().parents[2] / "src" / "koras_health_connect"
    for f in src.rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "entry_points" not in text and "importlib.import_module" not in text and "__import__(" not in text, f
