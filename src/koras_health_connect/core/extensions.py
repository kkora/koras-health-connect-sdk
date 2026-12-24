"""Extensible provider registration (HC-SDK-094).

Third-party adapters are added only by explicit calls with a factory; the SDK never discovers or
imports plugins automatically (no entry points, no dynamic imports by name). Registration:

1. requires a ``ProviderAdapter`` subclass with a compatible declared contract version;
2. requires policy metadata: an existing source policy, or a new one passed explicitly;
3. runs the contract suite on a separate instance from the factory (unless the adapter needs
   network, which is verified by its own mock-transport tests) and rejects nonconforming adapters;
4. runs under a network guard: any connection or DNS attempt during registration is rejected.
"""

from __future__ import annotations

from collections.abc import Callable

from koras_health_connect.abstractions.adapter import ProviderAdapter
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.errors import ConfigurationError, PolicyDeniedError
from koras_health_connect.core.registry import RegistryEntry
from koras_health_connect.core.versioning import is_contract_compatible
from koras_health_connect.privacy.source_policy import HELD_SOURCES, SourcePolicy
from koras_health_connect.testing.contract import _NetworkAttempt, _no_network, run_contract_suite


def register_extension(
    sdk: HealthConnect,
    factory: Callable[[], ProviderAdapter],
    *,
    policy: SourcePolicy | None = None,
    verify_contract: bool = True,
) -> RegistryEntry:
    try:
        with _no_network() as attempts:
            adapter = factory()
            if not isinstance(adapter, ProviderAdapter):
                raise ConfigurationError("Extension factory must return a ProviderAdapter.", code="HC-CFG-002")
            desc = adapter.descriptor
            if desc.source_id in HELD_SOURCES:
                raise PolicyDeniedError(code="HC-POL-002", details={"source": desc.source_id})
            if not is_contract_compatible(desc.contract_version):
                raise ConfigurationError(
                    "Extension contract version is not supported.",
                    code="HC-CFG-002",
                    details={"contract_version": desc.contract_version},
                )
            if policy is not None and policy.source_id != desc.source_id:
                raise ConfigurationError("Policy source does not match the adapter source.", code="HC-CFG-002")
            if policy is None and sdk.policies.get(desc.source_id) is None:
                raise ConfigurationError(
                    "Extensions must declare source policy metadata.",
                    code="HC-CFG-002",
                    details={"source": desc.source_id},
                )
            if verify_contract and not desc.requires_network:
                report = run_contract_suite(factory)
                if not report.passed:
                    raise ConfigurationError(
                        "Extension failed the adapter contract suite.",
                        code="HC-CFG-002",
                        details={"failed": ",".join(c.name for c in report.failures())[:256]},
                    )
            entry = sdk.register_adapter(adapter, policy=policy)
            if attempts:
                raise ConfigurationError("Network access attempted during registration.", code="HC-CFG-002")
            return entry
    except _NetworkAttempt as exc:
        raise ConfigurationError("Network access attempted during registration.", code="HC-CFG-002") from exc
