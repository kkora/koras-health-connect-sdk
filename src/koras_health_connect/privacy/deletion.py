"""User data deletion orchestration (HC-SDK-078).

The SDK coordinates a scoped, idempotent deletion request across consumer-registered storage
components and records each component's receipt. A request is COMPLETE only when every component
returns a COMPLETED receipt with an evidence reference. Partial failure stays INCOMPLETE and can
be retried with the same request ID. No upstream provider deletion is performed unless the
source policy permits it *and* the caller explicitly requests it with a sealed decision.
The SDK never claims deletion without consumer receipts.
"""

from __future__ import annotations

import threading
from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Protocol

from pydantic import Field, StringConstraints

from koras_health_connect.abstractions.contracts import (
    ContractModel,
    DataCategory,
    Destination,
    Operation,
    OperationOutcome,
    Purpose,
    RequestContext,
)
from koras_health_connect.core.clock import Clock, SystemClock
from koras_health_connect.core.errors import AuthorizationError, ConcurrencyConflictError
from koras_health_connect.privacy.audit import AuditAction, AuditLogger
from koras_health_connect.privacy.engine import PolicyEngine


class ReceiptStatus(StrEnum):
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


class DeletionReceipt(ContractModel):
    component: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_.-]{0,63}$")]
    status: ReceiptStatus
    deleted_count: int | None = Field(default=None, ge=0)
    evidence_ref: Annotated[str, StringConstraints(max_length=256)] | None = None


class DeletionStatus(StrEnum):
    PENDING = "pending"
    INCOMPLETE = "incomplete"
    COMPLETE = "complete"


class DeletionRequest(ContractModel):
    request_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]{8,64}$")]
    tenant_id: str
    subject_id: str
    source_id: str
    categories: frozenset[DataCategory] = Field(min_length=1)
    upstream_requested: bool = False


class DeletionState(ContractModel):
    request: DeletionRequest
    status: DeletionStatus
    receipts: tuple[DeletionReceipt, ...] = ()
    upstream_status: str = "not_requested"
    attempts: int = 0
    updated_at: datetime


class DeletionHandler(Protocol):
    """Consumer storage component that deletes a subject's data and returns a receipt."""

    name: str

    def delete(self, request: DeletionRequest) -> DeletionReceipt: ...


class UpstreamDeletionHandler(Protocol):
    def request_upstream_deletion(self, request: DeletionRequest) -> bool: ...


class DeletionCoordinator:
    def __init__(
        self,
        engine: PolicyEngine,
        handlers: Iterable[DeletionHandler],
        *,
        audit: AuditLogger | None = None,
        upstream: UpstreamDeletionHandler | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._engine = engine
        self._handlers = list(handlers)
        if not self._handlers:
            raise ValueError("at least one deletion handler is required")
        self._audit = audit
        self._upstream = upstream
        self._clock = clock or SystemClock()
        self._states: dict[tuple[str, str, str], DeletionState] = {}
        self._in_progress: set[tuple[str, str, str]] = set()
        self._lock = threading.RLock()

    def request(
        self, ctx: RequestContext, request_id: str, categories: Iterable[DataCategory], *, upstream: bool = False
    ) -> DeletionState:
        if ctx.purpose is not Purpose.DELETION or ctx.destination is not Destination.CONSUMER_STORAGE:
            raise AuthorizationError("Deletion requires a deletion-purpose context.")
        cats = frozenset(categories)
        req = DeletionRequest(
            request_id=request_id,
            tenant_id=ctx.tenant_id,
            subject_id=ctx.subject_id,
            source_id=ctx.source_id,
            categories=cats,
            upstream_requested=upstream,
        )
        key = (ctx.tenant_id, ctx.subject_id, request_id)
        with self._lock:
            existing = self._states.get(key)
            if existing is not None:
                if existing.request != req:
                    raise ConcurrencyConflictError("Request ID reused with different parameters.", code="HC-CON-002")
                if existing.status is DeletionStatus.COMPLETE:
                    return existing  # idempotent repeat
            if key in self._in_progress:
                raise ConcurrencyConflictError("Deletion request already in progress.")
            self._in_progress.add(key)
            if existing is None:
                self._states[key] = DeletionState(
                    request=req, status=DeletionStatus.PENDING, updated_at=self._clock.now()
                )
        try:
            return self._execute(ctx, req, key, existing, upstream, cats)
        finally:
            with self._lock:
                self._in_progress.discard(key)

    def _execute(
        self,
        ctx: RequestContext,
        req: DeletionRequest,
        key: tuple[str, str, str],
        existing: DeletionState | None,
        upstream: bool,
        cats: frozenset[DataCategory],
    ) -> DeletionState:
        # Deletion is the user's right: consent for the data is not required, but the request must
        # be scoped to the authenticated subject (enforced by the context) and audited.
        if self._audit is not None:
            self._audit.record(ctx, AuditAction.DELETION_REQUESTED, OperationOutcome.SUCCESS)
        receipts: dict[str, DeletionReceipt] = {r.component: r for r in (existing.receipts if existing else ())}
        for handler in self._handlers:
            prior = receipts.get(handler.name)
            if prior is not None and prior.status is ReceiptStatus.COMPLETED and prior.evidence_ref:
                continue
            try:
                receipt = handler.delete(req)
                if receipt.component != handler.name:
                    receipt = DeletionReceipt(component=handler.name, status=ReceiptStatus.FAILED)
            except Exception:  # noqa: BLE001 - a failing component leaves the request incomplete
                receipt = DeletionReceipt(component=handler.name, status=ReceiptStatus.FAILED)
            receipts[handler.name] = receipt
        upstream_status = existing.upstream_status if existing else "not_requested"
        if upstream and upstream_status not in ("requested",):
            upstream_status = self._upstream_delete(ctx, req, cats)
        complete = (
            all(r.status is ReceiptStatus.COMPLETED and bool(r.evidence_ref) for r in receipts.values())
            and len(receipts) == len(self._handlers)
            and upstream_status in ("not_requested", "requested")
        )
        state = DeletionState(
            request=req,
            status=DeletionStatus.COMPLETE if complete else DeletionStatus.INCOMPLETE,
            receipts=tuple(sorted(receipts.values(), key=lambda r: r.component)),
            upstream_status=upstream_status,
            attempts=(existing.attempts if existing else 0) + 1,
            updated_at=self._clock.now(),
        )
        with self._lock:
            self._states[key] = state
        if self._audit is not None:
            self._audit.record(
                ctx, AuditAction.DELETION_RECEIPT, OperationOutcome.SUCCESS if complete else OperationOutcome.PARTIAL
            )
        return state

    def _upstream_delete(self, ctx: RequestContext, req: DeletionRequest, cats: frozenset[DataCategory]) -> str:
        decision = self._engine.decide(ctx, Operation.DELETE, cats, upstream=True)
        if not decision.allowed or self._upstream is None:
            return "denied"
        try:
            return "requested" if self._upstream.request_upstream_deletion(req) else "failed"
        except Exception:  # noqa: BLE001
            return "failed"

    def status(self, ctx: RequestContext, request_id: str) -> DeletionState | None:
        with self._lock:
            return self._states.get((ctx.tenant_id, ctx.subject_id, request_id))
