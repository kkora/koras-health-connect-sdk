"""Audit logging (HC-SDK-080, ADR-014).

Structured, minimal audit events for scoped decisions and state transitions, written to a
consumer-injected append-only sink. Events carry action, outcome, policy version, decision
reasons, error code and correlation ID, plus a keyed pseudonymous ``scope_ref`` instead of raw
tenant/subject identifiers. No raw payloads, values or secrets.

When audit is *required* (the default for sensitive operations), a sink failure raises
``HC-POL-005`` so the operation is blocked rather than performed unaudited.
"""

from __future__ import annotations

import hashlib
import hmac
import itertools
import secrets
import threading
import uuid
from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable

from koras_health_connect.abstractions.contracts import ContractModel, OperationOutcome, RequestContext
from koras_health_connect.core.clock import Clock, SystemClock
from koras_health_connect.core.errors import ERROR_CODES, PolicyDeniedError
from koras_health_connect.privacy.engine import AccessDecision


class AuditAction(StrEnum):
    POLICY_DECISION = "policy_decision"
    ADAPTER_READ = "adapter_read"
    FILE_IMPORT = "file_import"
    RECORDS_PERSISTED = "records_persisted"
    CHECKPOINT_COMMITTED = "checkpoint_committed"
    CHECKPOINT_REJECTED = "checkpoint_rejected"
    CHECKPOINT_RESET = "checkpoint_reset"
    AI_DISCLOSURE = "ai_disclosure"
    EXPORT = "export"
    DELETION_REQUESTED = "deletion_requested"
    DELETION_RECEIPT = "deletion_receipt"
    CONSENT_REVOKED = "consent_revoked"
    CONNECTION_CHANGED = "connection_changed"
    TOKEN_STORED = "token_stored"
    TOKEN_DELETED = "token_deleted"
    TOKEN_ROTATED = "token_rotated"


class AuditEvent(ContractModel):
    event_id: str
    sequence: int
    timestamp: datetime
    action: AuditAction
    outcome: OperationOutcome
    scope_ref: str
    source_id: str
    purpose: str
    destination: str
    correlation_id: str
    policy_version: str | None = None
    decision_id: str | None = None
    reasons: tuple[str, ...] = ()
    error_code: str | None = None
    record_count: int | None = None


@runtime_checkable
class AuditSink(Protocol):
    def append(self, event: AuditEvent) -> None: ...


class InMemoryAuditSink:
    """Append-only reference sink (tests, samples)."""

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []
        self._lock = threading.Lock()

    def append(self, event: AuditEvent) -> None:
        with self._lock:
            self._events.append(event)

    def events(self, scope_ref: str | None = None) -> list[AuditEvent]:
        with self._lock:
            return [e for e in self._events if scope_ref is None or e.scope_ref == scope_ref]


class AuditLogger:
    def __init__(
        self, sink: AuditSink | None, *, key: bytes | None = None, required: bool = True, clock: Clock | None = None
    ) -> None:
        self._sink = sink
        self._key = key if key is not None else secrets.token_bytes(32)
        if len(self._key) < 32:
            raise ValueError("audit pseudonymization key must be at least 32 bytes")
        self.required = required
        self._clock = clock or SystemClock()
        self._seq = itertools.count(1)
        self._lock = threading.Lock()

    def scope_ref(self, ctx: RequestContext) -> str:
        msg = "\x1f".join((ctx.tenant_id, ctx.subject_id)).encode()
        return "sr_" + hmac.new(self._key, msg, hashlib.sha256).hexdigest()[:32]

    def record(
        self,
        ctx: RequestContext,
        action: AuditAction,
        outcome: OperationOutcome,
        *,
        decision: AccessDecision | None = None,
        error_code: str | None = None,
        record_count: int | None = None,
        reasons: Sequence[str] = (),
    ) -> AuditEvent | None:
        if error_code is not None and error_code not in ERROR_CODES:
            error_code = "HC-SYS-001"
        with self._lock:
            seq = next(self._seq)
        event = AuditEvent(
            event_id=uuid.uuid4().hex,
            sequence=seq,
            timestamp=self._clock.now(),
            action=action,
            outcome=outcome,
            scope_ref=self.scope_ref(ctx),
            source_id=ctx.source_id,
            purpose=ctx.purpose.value,
            destination=ctx.destination.value,
            correlation_id=ctx.correlation_id,
            policy_version=decision.policy_version if decision else None,
            decision_id=decision.decision_id if decision else None,
            reasons=tuple(decision.reasons if decision else reasons)[:16],
            error_code=error_code,
            record_count=record_count,
        )
        if self._sink is None:
            if self.required:
                raise PolicyDeniedError(code="HC-POL-005")
            return None
        try:
            self._sink.append(event)
        except Exception as exc:
            if self.required:
                raise PolicyDeniedError(code="HC-POL-005") from exc
            return None
        return event
