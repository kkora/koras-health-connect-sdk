"""Provider capability registry (HC-SDK-087).

Explicit registration of adapters with their declared capabilities, contract version and policy
readiness. Registration never implies permission: an adapter whose source policy is not usable,
or that needs network access not enabled in configuration, is kept as a CANDIDATE and lookups
for it fail closed. Policy-hold sources are refused outright. The registry performs no network
discovery.
"""

from __future__ import annotations

import threading
from enum import StrEnum

from koras_health_connect.abstractions.adapter import AdapterDescriptor, ProviderAdapter, ReadAuthority
from koras_health_connect.abstractions.contracts import ContractModel
from koras_health_connect.core.config import SDKConfig
from koras_health_connect.core.errors import ConfigurationError, NotFoundError, PolicyDeniedError
from koras_health_connect.core.versioning import is_contract_compatible
from koras_health_connect.privacy.source_policy import PolicyRegistry, SourceStatus, is_held


class AdapterState(StrEnum):
    ENABLED = "enabled"
    CANDIDATE = "candidate"


class RegistryEntry(ContractModel):
    descriptor: AdapterDescriptor
    state: AdapterState
    reason: str | None = None


class ProviderRegistry:
    def __init__(self, config: SDKConfig, policies: PolicyRegistry, authority: ReadAuthority) -> None:
        self._config = config
        self._policies = policies
        self._authority = authority
        self._entries: dict[str, tuple[ProviderAdapter, RegistryEntry]] = {}
        self._lock = threading.RLock()

    def register(self, adapter: ProviderAdapter) -> RegistryEntry:
        if not isinstance(adapter, ProviderAdapter):
            raise ConfigurationError("Adapters must subclass ProviderAdapter.", code="HC-CFG-002")
        for guarded in ("read_page", "_validate_page", "bind_authority"):
            if getattr(type(adapter), guarded) is not getattr(ProviderAdapter, guarded):
                # The authorization and output checks must not be replaced by an adapter.
                raise ConfigurationError(
                    "Adapters must not override SDK enforcement methods.",
                    code="HC-CFG-002",
                    details={"method": guarded},
                )
        try:
            desc = adapter.descriptor
            if not isinstance(desc, AdapterDescriptor):
                raise TypeError("descriptor")
        except Exception as exc:
            raise ConfigurationError("Adapter descriptor is invalid.", code="HC-CFG-002") from exc
        if not is_contract_compatible(desc.contract_version):
            raise ConfigurationError(
                "Adapter contract version is not supported.",
                code="HC-CFG-002",
                details={"contract_version": desc.contract_version},
            )
        if is_held(desc.source_id):
            raise PolicyDeniedError(code="HC-POL-002", details={"source": desc.source_id})
        state, reason = self._evaluate(desc)
        entry = RegistryEntry(descriptor=desc, state=state, reason=reason)
        with self._lock:
            for existing, existing_entry in self._entries.values():
                if existing_entry.descriptor.adapter_id == desc.adapter_id or existing is adapter:
                    raise ConfigurationError(
                        "Duplicate adapter registration.", code="HC-CFG-002", details={"adapter_id": desc.adapter_id}
                    )
            if desc.source_id in self._entries:
                raise ConfigurationError(
                    "Source already has a registered adapter.", code="HC-CFG-002", details={"source": desc.source_id}
                )
            if state is AdapterState.ENABLED:
                adapter.bind_authority(self._authority)
            self._entries[desc.source_id] = (adapter, entry)
        return entry

    def _evaluate(self, desc: AdapterDescriptor) -> tuple[AdapterState, str | None]:
        policy = self._policies.get(desc.source_id)
        if policy is None:
            return AdapterState.CANDIDATE, "no_source_policy"
        if not policy.usable:
            return AdapterState.CANDIDATE, f"source_{policy.status.value}"
        if policy.status is SourceStatus.TEST_ONLY and not self._config.allow_test_only_sources:
            return AdapterState.CANDIDATE, "test_only_source_in_production"
        if desc.max_page_size > self._config.max_page_size:
            return AdapterState.CANDIDATE, "page_size_exceeds_config"
        if desc.requires_network:
            live_ok = (
                self._config.allow_network
                and desc.source_id in self._config.enabled_live_providers
                and policy.live_access
                and policy.status is SourceStatus.APPROVED
            )
            if not live_ok:
                return AdapterState.CANDIDATE, "live_access_not_enabled"
        return AdapterState.ENABLED, None

    def get(self, source_id: str) -> ProviderAdapter:
        with self._lock:
            item = self._entries.get(source_id)
        if item is None:
            raise NotFoundError(details={"source": source_id[:64]})
        adapter, entry = item
        if entry.state is not AdapterState.ENABLED:
            raise PolicyDeniedError(code="HC-POL-002", details={"reason": entry.reason or "candidate"})
        return adapter

    def entry(self, source_id: str) -> RegistryEntry | None:
        with self._lock:
            item = self._entries.get(source_id)
        return item[1] if item else None

    def entries(self) -> list[RegistryEntry]:
        with self._lock:
            return [e for _, e in sorted(self._entries.values(), key=lambda x: x[1].descriptor.source_id)]

    def refresh(self, source_id: str) -> RegistryEntry:
        """Re-evaluate readiness after a policy change (e.g. a documented activation)."""
        with self._lock:
            item = self._entries.get(source_id)
            if item is None:
                raise NotFoundError()
            adapter, old = item
            state, reason = self._evaluate(old.descriptor)
            entry = RegistryEntry(descriptor=old.descriptor, state=state, reason=reason)
            if state is AdapterState.ENABLED:
                adapter.bind_authority(self._authority)
            self._entries[source_id] = (adapter, entry)
            return entry
