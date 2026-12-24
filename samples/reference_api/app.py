"""KORAS Health Connect reference API — a local, synthetic-only HTTP facade over the SDK.

Purpose: let developers and the Postman collection exercise SDK behaviour (consent, policy, sync, file import,
AI disclosure gating, export, deletion, audit) over HTTP. It is a *sample*, not a product:

- it binds to the loopback interface only and refuses any other host;
- it runs the SDK in synthetic mode with the synthetic simulator and offline-file sources; live providers stay
  disabled and the SDK's default transport refuses all network access;
- API keys are development keys (from ``KHC_REF_API_KEYS`` or generated at start-up); they map to a tenant
  and authorize nothing outside this process;
- storage is in memory and disappears when the process stops; deletion receipts prove nothing about consumer
  infrastructure;
- a fixed-window rate limiter simulates provider-style 429 responses with ``Retry-After``.

The core package never imports this module (``tests/unit/test_architecture.py``).
"""

from __future__ import annotations

import os
import re
import secrets
import threading
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from koras_health_connect import (
    ConsentGrant,
    DataCategory,
    Destination,
    HealthConnect,
    InMemoryCheckpointStore,
    Purpose,
    ReadQuery,
    RequestContext,
    SyncEngine,
)
from koras_health_connect._version import __version__
from koras_health_connect.abstractions.contracts import Operation, OperationOutcome, RecordScope
from koras_health_connect.core.errors import (
    AuthorizationError,
    ContractValidationError,
    ErrorCategory,
    HealthConnectError,
    NotFoundError,
    PolicyDeniedError,
    RateLimitedError,
)
from koras_health_connect.models import CanonicalRecord
from koras_health_connect.privacy.audit import AuditAction, InMemoryAuditSink
from koras_health_connect.privacy.deletion import DeletionCoordinator, DeletionReceipt, DeletionRequest, ReceiptStatus
from koras_health_connect.privacy.engine import denial_code
from koras_health_connect.privacy.isolation import ScopedStore
from koras_health_connect.privacy.portability import ExportFormat
from koras_health_connect.privacy.revocation import CleanupKind
from koras_health_connect.privacy.sensitive import disclosure_projection
from koras_health_connect.providers.catalog import CATALOG
from koras_health_connect.providers.synthetic import SyntheticProviderAdapter
from koras_health_connect.synchronization.checkpoint import DurableAck, RecordBatch
from koras_health_connect.synchronization.engine import SyncMode
from koras_health_connect.synchronization.retry import RetryPolicy

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
ISSUER = "synthetic-issuer"  # the synthetic SDK's development issuer; trusted by nothing else
FILE_SOURCES = {"gpx": "file.gpx", "tcx": "file.tcx", "csv": "file.csv", "json": "file.json"}  # FIT: licence pending
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_STATUS = {
    ErrorCategory.VALIDATION: 422,
    ErrorCategory.AUTHORIZATION: 403,
    ErrorCategory.POLICY: 403,
    ErrorCategory.RATE_LIMIT: 429,
    ErrorCategory.TRANSIENT: 503,
    ErrorCategory.UNAVAILABLE: 503,
    ErrorCategory.TRANSPORT: 502,
    ErrorCategory.CANCELLED: 409,
    ErrorCategory.CONFLICT: 409,
    ErrorCategory.NOT_FOUND: 404,
    ErrorCategory.CONFIGURATION: 500,
    ErrorCategory.INTEGRITY: 500,
    ErrorCategory.INTERNAL: 500,
}


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8787
    api_keys: dict[str, str] = field(default_factory=dict)  # dev key -> tenant ID
    rate_limit: int = 120  # requests per window per key
    rate_window_seconds: float = 60.0
    synthetic_days: int = 14

    @classmethod
    def from_env(cls) -> Settings:
        """``KHC_REF_API_KEYS="key1:tenant-a,key2:tenant-b"``; without it one random key is generated."""
        raw = os.environ.get("KHC_REF_API_KEYS", "")
        keys: dict[str, str] = {}
        for pair in filter(None, (p.strip() for p in raw.split(","))):
            key, _, tenant = pair.partition(":")
            if len(key) < 16 or not _ID.match(tenant):
                raise SystemExit("KHC_REF_API_KEYS entries must be '<key of 16+ chars>:<tenant-id>'")
            keys[key] = tenant
        return cls(
            host=os.environ.get("KHC_REF_API_HOST", "127.0.0.1"),
            port=int(os.environ.get("KHC_REF_API_PORT", "8787")),
            api_keys=keys or {"dev-" + secrets.token_urlsafe(24): "tenant-dev"},
            rate_limit=int(os.environ.get("KHC_REF_API_RATE_LIMIT", "120")),
        )


def require_loopback(host: str) -> str:
    if host not in LOOPBACK_HOSTS:
        raise SystemExit(f"The reference API binds to loopback only (got {host!r}).")
    return host


# --- in-memory storage that can honour deletion requests ------------------------------------------------
class ReferenceStore:
    """RecordSink + DeletionHandler over a scoped in-memory store (development only)."""

    name = "reference.memory"

    def __init__(self) -> None:
        self._store: ScopedStore[CanonicalRecord] = ScopedStore()
        self._lock = threading.Lock()

    @staticmethod
    def _ctx(tenant: str, subject: str, source: str) -> RequestContext:
        return RequestContext(
            tenant_id=tenant,
            subject_id=subject,
            source_id=source,
            purpose=Purpose.SYNC,
            destination=Destination.CONSUMER_STORAGE,
        )

    def persist(self, batch: RecordBatch) -> DurableAck:
        ctx = self._ctx(batch.scope.tenant_id, batch.scope.subject_id, batch.source_id)
        with self._lock:
            for r in batch.records:
                self._store.put(ctx, f"{batch.source_id}:{r.record_id}", r)
        return DurableAck(
            batch_id=batch.batch_id,
            tenant_id=batch.scope.tenant_id,
            subject_id=batch.scope.subject_id,
            success=True,
            accepted_record_ids=batch.record_ids,
            persisted_count=len(batch.record_ids),
        )

    def records(self, scope: RecordScope, source_id: str | None = None) -> list[CanonicalRecord]:
        ctx = self._ctx(scope.tenant_id, scope.subject_id, source_id or "synthetic")
        with self._lock:
            out = [r for _, r in self._store.items(ctx)]
        return [r for r in out if source_id is None or r.provenance.source_id == source_id]

    def delete_source(self, tenant: str, subject: str, source: str) -> int:
        """Remove everything stored for a subject and source (consent revocation cleanup)."""
        ctx = self._ctx(tenant, subject, source)
        with self._lock:
            keys = [k for k, r in self._store.items(ctx) if r.provenance.source_id == source]
            return sum(int(self._store.delete(ctx, k)) for k in keys)

    def delete(self, request: DeletionRequest) -> DeletionReceipt:
        ctx = self._ctx(request.tenant_id, request.subject_id, request.source_id)
        deleted = 0
        with self._lock:
            for key, record in list(self._store.items(ctx)):
                if record.provenance.source_id == request.source_id and record.required_categories & request.categories:
                    deleted += int(self._store.delete(ctx, key))
        return DeletionReceipt(
            component=self.name, status=ReceiptStatus.COMPLETED, deleted_count=deleted, evidence_ref="in-memory"
        )


class DerivedStateHandler:
    """DeletionHandler for the sync engine's derived state, so COMPLETE needs a receipt from every component."""

    name = "reference.derived"

    def __init__(self, engine: SyncEngine) -> None:
        self._engine = engine

    def delete(self, request: DeletionRequest) -> DeletionReceipt:
        self._engine.purge_derived_state(request.tenant_id, request.subject_id, request.source_id)
        return DeletionReceipt(component=self.name, status=ReceiptStatus.COMPLETED, evidence_ref="in-memory")


# --- rate limiting simulation ------------------------------------------------------------------------
class FixedWindowLimiter:
    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit, self._window, self._clock = limit, window, clock
        self._counts: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> float | None:
        """None if allowed, else seconds until the window resets."""
        now = self._clock()
        with self._lock:
            start, count = self._counts.get(key, (now, 0))
            if now - start >= self._window:
                start, count = now, 0
            if count >= self._limit:
                return max(0.0, self._window - (now - start))
            self._counts[key] = (start, count + 1)
            return None


# --- request/response bodies ---------------------------------------------------------------------------
class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ConsentIn(_Body):
    grant_id: Annotated[str, Field(pattern=_ID.pattern)]
    source_id: Annotated[str, Field(pattern=_ID.pattern)]
    categories: frozenset[DataCategory] = Field(min_length=1)
    purposes: frozenset[Purpose] = Field(min_length=1)
    destinations: frozenset[Destination] = Field(min_length=1)
    valid_hours: int = Field(default=24, ge=1, le=24 * 30)
    version: int = Field(default=1, ge=1)


class SyncIn(_Body):
    categories: frozenset[DataCategory] = Field(min_length=1)
    mode: SyncMode = SyncMode.MANUAL
    page_size: int = Field(default=50, ge=1, le=500)


class DisclosureIn(_Body):
    source_id: Annotated[str, Field(pattern=_ID.pattern)]
    include_paths: list[Annotated[str, Field(max_length=64)]] | None = Field(default=None, max_length=32)


class ExportIn(_Body):
    source_id: Annotated[str, Field(pattern=_ID.pattern)]
    format: ExportFormat = ExportFormat.JSON


class DeletionIn(_Body):
    source_id: Annotated[str, Field(pattern=_ID.pattern)]
    request_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]{8,64}$")]
    categories: frozenset[DataCategory] = Field(min_length=1)


# --- caller identity (development API keys) --------------------------------------------------------------
def caller(
    request: Request,
    x_api_key: Annotated[str | None, Header()] = None,
    x_subject_id: Annotated[str | None, Header()] = None,
) -> tuple[str, str]:
    """Resolve the tenant from a development key, apply the rate limit, and require a subject header."""
    settings: Settings = request.app.state.settings
    limiter: FixedWindowLimiter = request.app.state.limiter
    tenant = next((t for k, t in settings.api_keys.items() if x_api_key and secrets.compare_digest(k, x_api_key)), None)
    if tenant is None:
        raise AuthorizationError(code="HC-AUTH-001")
    wait = limiter.check(x_api_key or "")
    if wait is not None:
        raise RateLimitedError(retry_after=wait)
    if not x_subject_id or not _ID.match(x_subject_id):
        raise ContractValidationError("X-Subject-Id header is required.", details={"field": "X-Subject-Id"})
    return tenant, x_subject_id


Caller = Annotated[tuple[str, str], Depends(caller)]


# --- application ---------------------------------------------------------------------------------------
@dataclass
class Runtime:
    sdk: HealthConnect
    verifier: Any
    store: ReferenceStore
    engine: SyncEngine
    deletions: DeletionCoordinator
    audit_sink: InMemoryAuditSink


def build_runtime(settings: Settings) -> Runtime:
    sdk, verifier = HealthConnect.synthetic()
    audit_sink = sdk.audit._sink  # the synthetic SDK's in-memory reference sink
    assert isinstance(audit_sink, InMemoryAuditSink)
    sdk.register_adapter(SyntheticProviderAdapter(days=settings.synthetic_days))
    store = ReferenceStore()
    engine = SyncEngine(
        sdk, store, InMemoryCheckpointStore(), retry=RetryPolicy(sdk.config.retry, sleeper=lambda s, c: c.cancelled)
    )
    deletions = DeletionCoordinator(sdk.engine, [store, DerivedStateHandler(engine)], audit=sdk.audit, clock=sdk.clock)
    # Consent revocation deletes what was stored for that source (the engine purges its own derived state).
    sdk.revocation.on_revoke(store.delete_source)
    return Runtime(sdk, verifier, store, engine, deletions, audit_sink)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    if not settings.api_keys:
        raise ValueError("at least one development API key is required")
    rt = build_runtime(settings)
    limiter = FixedWindowLimiter(settings.rate_limit, settings.rate_window_seconds)
    app = FastAPI(
        title="KORAS Health Connect reference API",
        version=__version__,
        description=(
            "Local, synthetic-only sample API over the KORAS Health Connect SDK. Loopback only, development "
            "keys only, in-memory storage, no live provider access."
        ),
    )
    app.state.runtime = rt
    app.state.settings = settings
    app.state.limiter = limiter

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({".".join(str(p) for p in e.get("loc", ())[1:]) for e in exc.errors()})[:8]
        err = ContractValidationError("Request failed validation.", details={"fields": ",".join(fields)[:200]})
        return await sdk_error(request, err)

    @app.middleware("http")
    async def correlation(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        cid = request.headers.get("X-Correlation-Id", "")
        request.state.correlation_id = cid if re.fullmatch(r"[A-Za-z0-9-]{8,64}", cid) else uuid.uuid4().hex
        response = await call_next(request)
        response.headers["X-Correlation-Id"] = request.state.correlation_id
        return response

    @app.exception_handler(HealthConnectError)
    async def sdk_error(request: Request, exc: HealthConnectError) -> JSONResponse:
        headers = {"X-Correlation-Id": getattr(request.state, "correlation_id", exc.correlation_id)}
        if exc.retry_after is not None:
            headers["Retry-After"] = str(max(1, round(exc.retry_after)))
        body = exc.to_dict() | {"correlation_id": headers["X-Correlation-Id"]}
        return JSONResponse({"error": body}, status_code=_STATUS.get(exc.category, 500), headers=headers)

    def ctx_for(
        who: tuple[str, str], source_id: str, purpose: Purpose, destination: Destination, cid: str
    ) -> RequestContext:
        return RequestContext(
            tenant_id=who[0],
            subject_id=who[1],
            source_id=source_id,
            purpose=purpose,
            destination=destination,
            correlation_id=cid,
        )

    @app.get("/health", tags=["meta"])
    def health() -> dict[str, Any]:
        """Liveness. Unauthenticated; reveals no configuration beyond the fixed safety posture."""
        return {"status": "ok", "sdk_version": __version__, "mode": "synthetic", "live_providers": False}

    @app.get("/v1/sources", tags=["sources"])
    def sources(who: Caller) -> dict[str, Any]:
        """Source policies and the provider catalog: every live provider is blocked or on policy hold."""
        policies = [
            {"source_id": p.source_id, "status": p.status.value, "live_access": p.live_access}
            for p in (rt.sdk.policies.get(s) for s in sorted(rt.sdk.policies.sources()))
            if p is not None
        ]
        catalog = [
            {"feature_id": e.feature_id, "source_id": e.source_id, "status": e.status.value, "access": e.access_model}
            for e in CATALOG
        ]
        return {"policies": policies, "catalog": catalog}

    @app.post("/v1/consents", status_code=201, tags=["consent"])
    def grant_consent(body: ConsentIn, who: Caller) -> dict[str, Any]:
        """Record a consent grant signed by the development issuer (stands in for the consumer's auth system)."""
        now = rt.sdk.clock.now()
        grant = rt.verifier.sign(
            ConsentGrant(
                grant_id=body.grant_id,
                version=body.version,
                tenant_id=who[0],
                subject_id=who[1],
                source_id=body.source_id,
                categories=body.categories,
                purposes=body.purposes,
                destinations=body.destinations,
                issued_at=now - timedelta(seconds=1),
                expires_at=now + timedelta(hours=body.valid_hours),
                issuer=ISSUER,
            )
        )
        rt.sdk.consent_store.put(grant)
        return {
            "grant_id": grant.grant_id,
            "version": grant.version,
            "source_id": grant.source_id,
            "expires_at": grant.expires_at.isoformat(),
        }

    @app.delete("/v1/consents/{grant_id}", tags=["consent"])
    def revoke_consent(grant_id: str, who: Caller) -> dict[str, Any]:
        """Revoke a grant: in-flight work is cancelled and derived state is purged."""
        if not _ID.match(grant_id):
            raise ContractValidationError("Invalid grant ID.")
        result = rt.sdk.revocation.revoke(who[0], who[1], grant_id)
        # Stored data and derived state were removed by the revocation listeners; this process holds no
        # provider credentials. Each cleanup task is closed with the component that performed it.
        evidence = {
            CleanupKind.DELETE_STORED_DATA: ReferenceStore.name,
            CleanupKind.PURGE_CACHES: DerivedStateHandler.name,
            CleanupKind.REMOVE_CREDENTIALS: "none-held",
        }
        tasks = [
            rt.sdk.revocation.complete_cleanup(t.task_id, evidence_ref=evidence[t.kind]) for t in result.cleanup_tasks
        ]
        return {
            "grant_id": grant_id,
            "revoked": True,
            "cleanup_tasks": [
                {"kind": t.kind.value, "status": t.status.value, "evidence": t.evidence_ref} for t in tasks
            ],
        }

    @app.post("/v1/sources/{source_id}/sync", tags=["sync"])
    def sync(source_id: str, body: SyncIn, who: Caller, request: Request) -> dict[str, Any]:
        """Run one synchronization of the source (policy, consent and revocation are enforced by the SDK)."""
        if not _ID.match(source_id):
            raise ContractValidationError("Invalid source ID.")
        ctx = ctx_for(who, source_id, Purpose.SYNC, Destination.CONSUMER_STORAGE, request.state.correlation_id)
        if rt.sdk.registry.entry(source_id) is None:
            decision = rt.sdk.engine.decide(ctx, Operation.STORE, body.categories)
            if not decision.allowed:  # report the policy reason (blocked, held, no consent) before "not found"
                raise PolicyDeniedError(code=denial_code(decision))
            raise NotFoundError("No adapter is registered for this source.")
        result = rt.engine.run(ctx, ReadQuery(categories=body.categories, page_size=body.page_size), mode=body.mode)
        return result.to_json_dict()

    @app.post("/v1/imports/{file_format}", tags=["import"])
    async def import_file(file_format: str, request: Request, who: Caller) -> dict[str, Any]:
        """Import one offline export file (raw request body). Size and structure limits are enforced."""
        source = FILE_SOURCES.get(file_format)
        if source is None:
            raise ContractValidationError("Unsupported file format.", details={"field": "file_format"})
        limit = rt.sdk.config.file_limits.max_bytes
        data = b""
        async for chunk in request.stream():
            data += chunk
            if len(data) > limit:
                raise ContractValidationError("File too large.", code="HC-VAL-002")
        ctx = ctx_for(who, source, Purpose.SYNC, Destination.CONSUMER_STORAGE, request.state.correlation_id)
        (result,) = rt.engine.import_files(ctx, [data])
        return result.to_json_dict()

    @app.get("/v1/records", tags=["records"])
    def records(who: Caller, request: Request, source_id: str = "synthetic", limit: int = 100) -> dict[str, Any]:
        """Display this subject's stored records from one source: only categories the policy and consent allow
        for display, within retention, projected without identifiers; the decisions are audited."""
        if not _ID.match(source_id) or not 1 <= limit <= 1000:
            raise ContractValidationError("Invalid query parameters.")
        ctx = ctx_for(who, source_id, Purpose.DISPLAY, Destination.USER_DISPLAY, request.state.correlation_id)
        stored = rt.sdk.retention.filter_readable(
            ctx, rt.store.records(RecordScope(tenant_id=who[0], subject_id=who[1]), source_id)
        )
        allowed: set[DataCategory] = set()
        for cat in sorted({c for r in stored for c in r.required_categories}):
            decision = rt.sdk.engine.decide(ctx, Operation.DISPLAY, {cat})
            rt.sdk.audit.record(
                ctx,
                AuditAction.POLICY_DECISION,
                OperationOutcome.SUCCESS if decision.allowed else OperationOutcome.DENIED,
                decision=decision,
            )
            if decision.allowed:
                allowed.add(cat)
        shown = [r for r in stored if r.required_categories <= allowed]
        return {
            "count": len(shown),
            "withheld": len(stored) - len(shown),
            "records": [disclosure_projection(r, allowed_categories=allowed) for r in shown[:limit]],
        }

    @app.post("/v1/ai-disclosures", tags=["ai"])
    def ai_disclosure(body: DisclosureIn, who: Caller, request: Request) -> dict[str, Any]:
        """Evaluate what stored records may be disclosed to an AI assistant. Nothing is sent anywhere."""
        ctx = ctx_for(
            who, body.source_id, Purpose.AI_DISCLOSURE, Destination.AI_ASSISTANT, request.state.correlation_id
        )
        stored = rt.store.records(RecordScope(tenant_id=who[0], subject_id=who[1]), body.source_id)
        decision = rt.sdk.ai.evaluate(ctx, stored, include_paths=body.include_paths)
        return decision.to_json_dict()

    @app.post("/v1/exports", tags=["portability"])
    def export(body: ExportIn, who: Caller, request: Request) -> dict[str, Any]:
        """Export this subject's stored records from one source (JSON, NDJSON or formula-safe CSV)."""
        ctx = ctx_for(who, body.source_id, Purpose.EXPORT, Destination.USER_EXPORT, request.state.correlation_id)
        stored = rt.store.records(RecordScope(tenant_id=who[0], subject_id=who[1]), body.source_id)
        return rt.sdk.exporter.export(ctx, stored, body.format).to_json_dict()

    @app.post("/v1/deletions", status_code=202, tags=["deletion"])
    def delete(body: DeletionIn, who: Caller, request: Request) -> dict[str, Any]:
        """Delete stored data for this subject and source; returns receipts (in-memory store only)."""
        ctx = ctx_for(who, body.source_id, Purpose.DELETION, Destination.CONSUMER_STORAGE, request.state.correlation_id)
        return rt.deletions.request(ctx, body.request_id, body.categories).to_json_dict()

    @app.get("/v1/audit", tags=["audit"])
    def audit(who: Caller) -> dict[str, Any]:
        """This subject's audit events (pseudonymous scope reference, no payloads)."""
        ctx = ctx_for(who, "synthetic", Purpose.SUPPORT, Destination.USER_DISPLAY, uuid.uuid4().hex)
        events = rt.audit_sink.events(rt.sdk.audit.scope_ref(ctx))
        return {"count": len(events), "events": [e.to_json_dict() for e in events[-200:]]}

    return app


def main() -> None:  # pragma: no cover - exercised manually and by the Newman runner
    import uvicorn

    settings = Settings.from_env()
    require_loopback(settings.host)
    app = create_app(settings)
    for key, tenant in settings.api_keys.items():
        print(f"development API key for {tenant}: {key}")  # dev-only key; never a production credential
    print(f"started {datetime.now(UTC).isoformat()} on http://{settings.host}:{settings.port}")
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":  # pragma: no cover
    main()
