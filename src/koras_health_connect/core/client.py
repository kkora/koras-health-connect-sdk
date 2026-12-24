"""SDK facade: initialization and dependency injection (HC-SDK-084).

``HealthConnect`` composes the SDK from injected consumer components. Each instance is fully
independent (no global state); constructing it opens no network connection and starts no
threads or schedulers.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterable
from datetime import timedelta

from koras_health_connect.abstractions.adapter import ProviderAdapter, ReadQuery, SyncPage, authorize_read
from koras_health_connect.abstractions.contracts import Operation, OperationOutcome, RequestContext
from koras_health_connect.core.cancellation import NEVER_CANCELLED, CancellationToken
from koras_health_connect.core.clock import Clock, SystemClock
from koras_health_connect.core.config import SDKConfig, SdkMode
from koras_health_connect.core.errors import ConfigurationError, HealthConnectError
from koras_health_connect.core.registry import ProviderRegistry, RegistryEntry
from koras_health_connect.normalization.provider_metrics import ExtensionRegistry, default_extension_registry
from koras_health_connect.observability.telemetry import Telemetry, TelemetrySink
from koras_health_connect.privacy.ai_disclosure import AIDisclosureGate
from koras_health_connect.privacy.audit import AuditAction, AuditLogger, AuditSink, InMemoryAuditSink
from koras_health_connect.privacy.consent import (
    ConsentEvaluator,
    ConsentStore,
    GrantVerifier,
    HmacGrantVerifier,
    InMemoryConsentStore,
)
from koras_health_connect.privacy.encryption import SecretVault, require_secure
from koras_health_connect.privacy.engine import PolicyEngine
from koras_health_connect.privacy.portability import Exporter
from koras_health_connect.privacy.retention import RetentionEvaluator
from koras_health_connect.privacy.revocation import RevocationCoordinator
from koras_health_connect.privacy.source_policy import PolicyRegistry, SourcePolicy


class HealthConnect:
    def __init__(
        self,
        config: SDKConfig | None = None,
        *,
        grant_verifier: GrantVerifier,
        consent_store: ConsentStore | None = None,
        policies: PolicyRegistry | None = None,
        audit_sink: AuditSink | None = None,
        audit_key: bytes | None = None,
        telemetry_sink: TelemetrySink | None = None,
        clock: Clock | None = None,
        extension_registry: ExtensionRegistry | None = None,
        vault: SecretVault | None = None,
    ) -> None:
        self.config = config or SDKConfig()
        if grant_verifier is None:
            raise ConfigurationError("A grant verifier is required; consent is never trusted implicitly.")
        if self.config.production:
            # The reference in-memory classes themselves are refused; consumer implementations are accepted.
            if consent_store is None or type(consent_store) is InMemoryConsentStore:
                raise ConfigurationError("Production mode requires a consumer consent store.")
            if self.config.audit_required and (audit_sink is None or type(audit_sink) is InMemoryAuditSink):
                raise ConfigurationError("Production mode requires a consumer audit sink.")
        if vault is not None:
            require_secure(vault.capabilities, production=self.config.production)
        self.clock = clock or SystemClock()
        self.consent_store = consent_store or InMemoryConsentStore()
        self.policies = policies or PolicyRegistry()
        self.extensions = extension_registry or default_extension_registry()
        self.vault = vault
        self.consent = ConsentEvaluator(self.consent_store, grant_verifier, self.clock)
        self.engine = PolicyEngine(
            self.policies,
            self.consent,
            clock=self.clock,
            allow_test_only_sources=self.config.allow_test_only_sources,
            live_network_allowed=self.config.allow_network,
            decision_ttl=timedelta(seconds=self.config.decision_ttl_seconds),
        )
        self.audit = AuditLogger(audit_sink, key=audit_key, required=self.config.audit_required, clock=self.clock)
        self.telemetry = Telemetry(telemetry_sink, enabled=self.config.telemetry_enabled, clock=self.clock)
        self.registry = ProviderRegistry(self.config, self.policies, self.engine)
        self.retention = RetentionEvaluator(self.policies, self.clock)
        self.ai = AIDisclosureGate(self.engine, retention=self.retention, audit=self.audit)
        self.exporter = Exporter(self.engine, retention=self.retention, audit=self.audit)
        self.revocation = RevocationCoordinator(self.consent_store, self.clock)
        self.telemetry.emit("sdk.initialized", OperationOutcome.SUCCESS, state=self.config.mode.value)

    # -- construction helpers ----------------------------------------------------------------
    @classmethod
    def synthetic(
        cls, *, clock: Clock | None = None, telemetry_sink: TelemetrySink | None = None, **kwargs: object
    ) -> tuple[HealthConnect, HmacGrantVerifier]:
        """Synthetic-mode instance with in-memory components and a fresh grant signing key.

        Returns the SDK and the verifier (whose ``sign`` method issues synthetic test grants).
        """
        verifier = HmacGrantVerifier(secrets.token_bytes(32), trusted_issuers=["synthetic-issuer"])
        sdk = cls(
            SDKConfig(mode=SdkMode.SYNTHETIC, telemetry_enabled=telemetry_sink is not None),
            grant_verifier=verifier,
            audit_sink=InMemoryAuditSink(),
            telemetry_sink=telemetry_sink,
            clock=clock,
            **kwargs,  # type: ignore[arg-type]
        )
        return sdk, verifier

    # -- adapters ----------------------------------------------------------------------------
    def register_adapter(self, adapter: ProviderAdapter, *, policy: SourcePolicy | None = None) -> RegistryEntry:
        if policy is not None:
            self.policies.register(policy)
        entry = self.registry.register(adapter)
        self.telemetry.emit(
            "adapter.registered",
            OperationOutcome.SUCCESS,
            state=entry.state.value,
            source_kind=entry.descriptor.source_kind.value,
        )
        return entry

    def read_page(self, ctx: RequestContext, query: ReadQuery, cancel: CancellationToken = NEVER_CANCELLED) -> SyncPage:
        """Policy-checked, audited read of one page from the context's source adapter."""
        adapter = self.registry.get(ctx.source_id)
        desc = adapter.descriptor
        with self.telemetry.span("adapter.read_page", source_kind=desc.source_kind.value) as span:
            decision = self.engine.decide(ctx, Operation.READ, query.categories, live_access=desc.requires_network)
            self.audit.record(
                ctx,
                AuditAction.POLICY_DECISION,
                OperationOutcome.SUCCESS if decision.allowed else OperationOutcome.DENIED,
                decision=decision,
            )
            if not decision.allowed:
                from koras_health_connect.core.errors import PolicyDeniedError
                from koras_health_connect.privacy.engine import denial_code

                raise PolicyDeniedError(
                    code=denial_code(decision), details={"reasons": ",".join(decision.reasons)[:256]}
                )
            request = authorize_read(
                self.engine, decision, ctx, query, desc.adapter_id, live_access=desc.requires_network
            )
            try:
                page = adapter.read_page(request, cancel)
            except HealthConnectError as err:
                self.audit.record(ctx, AuditAction.ADAPTER_READ, OperationOutcome.FAILED, error_code=err.code)
                raise
            self.audit.record(ctx, AuditAction.ADAPTER_READ, OperationOutcome.SUCCESS, record_count=len(page.records))
            span["records"] = len(page.records)
            return page

    def adapters(self) -> Iterable[RegistryEntry]:
        return self.registry.entries()

    def __repr__(self) -> str:
        return f"HealthConnect(mode={self.config.mode.value!r}, adapters={len(self.registry.entries())})"
