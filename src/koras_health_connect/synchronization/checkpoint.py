"""Synchronization checkpoints and durable acknowledgments (HC-SDK-060, ADR-008).

A checkpoint is keyed by tenant, subject, source, connection, query fingerprint and schema
version. It advances only via compare-and-set after the consumer's ``RecordSink`` returns a
``DurableAck`` that matches the batch exactly. Cursors are opaque and never logged; checkpoints
contain no tokens or health values.
"""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Protocol

from pydantic import Field, StringConstraints, model_validator

from koras_health_connect.abstractions.adapter import OpaqueCursor, ReadQuery
from koras_health_connect.abstractions.contracts import SCHEMA_VERSION, ContractModel, RecordScope, RequestContext
from koras_health_connect.core.errors import IntegrityError
from koras_health_connect.models import AnyRecord, CanonicalRecord
from koras_health_connect.privacy.isolation import ScopedStore


def query_fingerprint(source_id: str, query: ReadQuery, *, extra: str = "") -> str:
    """Stable hash of what is being synchronized (categories and window), excluding the cursor."""
    data = {
        "source": source_id,
        "categories": sorted(c.value for c in query.categories),
        "start": query.start.isoformat() if query.start else None,
        "end": query.end.isoformat() if query.end else None,
        "extra": extra,
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:32]


class CheckpointKey(ContractModel):
    tenant_id: str
    subject_id: str
    source_id: str
    connection_id: str | None = None
    query_fingerprint: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{16,64}$")]
    schema_version: str = SCHEMA_VERSION

    @classmethod
    def for_query(cls, ctx: RequestContext, query: ReadQuery, *, extra: str = "") -> CheckpointKey:
        return cls(
            tenant_id=ctx.tenant_id,
            subject_id=ctx.subject_id,
            source_id=ctx.source_id,
            connection_id=ctx.connection_id,
            query_fingerprint=query_fingerprint(ctx.source_id, query, extra=extra),
        )

    def storage_key(self) -> str:
        """Opaque, identifier-free key suitable for consumer storage indexes."""
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()

    def matches(self, ctx: RequestContext) -> bool:
        return (self.tenant_id, self.subject_id, self.source_id, self.connection_id) == (
            ctx.tenant_id,
            ctx.subject_id,
            ctx.source_id,
            ctx.connection_id,
        )


class CheckpointStatus(StrEnum):
    ACTIVE = "active"  # more pages available from cursor
    COMPLETE = "complete"  # window fully consumed
    RESET_REQUIRED = "reset_required"  # cursor expired or invalid; explicit reset plan needed


class Checkpoint(ContractModel):
    key: CheckpointKey
    version: int = Field(ge=1)
    cursor: OpaqueCursor | None = None
    status: CheckpointStatus
    committed_at: datetime
    records_committed: int = Field(default=0, ge=0)
    last_batch_id: str | None = None
    #: Latest record start committed by *completed* windows; incremental runs start from it minus a lookback.
    high_watermark: datetime | None = None
    #: Progress of an unfinished run. Promoted to ``high_watermark`` only when the window completes, so an
    #: interrupted newest-first run can never move the resume point past records it has not read.
    pending_watermark: datetime | None = None


class CheckpointStore(Protocol):
    """Consumer persistence. ``compare_and_set`` must be atomic for the key."""

    def get(self, key: CheckpointKey) -> Checkpoint | None: ...

    def compare_and_set(self, key: CheckpointKey, expected_version: int | None, new: Checkpoint) -> bool: ...


class InMemoryCheckpointStore:
    def __init__(self) -> None:
        self._data: dict[str, Checkpoint] = {}
        self._lock = threading.Lock()

    def get(self, key: CheckpointKey) -> Checkpoint | None:
        with self._lock:
            return self._data.get(key.storage_key())

    def compare_and_set(self, key: CheckpointKey, expected_version: int | None, new: Checkpoint) -> bool:
        if new.key != key:
            raise IntegrityError("Checkpoint key mismatch.")
        with self._lock:
            current = self._data.get(key.storage_key())
            current_version = current.version if current else None
            if current_version != expected_version or new.version != (expected_version or 0) + 1:
                return False
            self._data[key.storage_key()] = new
            return True


class RecordBatch(ContractModel):
    batch_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    scope: RecordScope
    source_id: str
    records: tuple[AnyRecord, ...]

    @model_validator(mode="after")
    def _same_source_and_scope(self) -> RecordBatch:
        for r in self.records:
            if r.provenance.source_id != self.source_id or r.scope != self.scope:
                raise ValueError("batch records must share the batch source and scope")
        return self

    @property
    def record_ids(self) -> frozenset[str]:
        return frozenset(r.record_id for r in self.records)


class DurableAck(ContractModel):
    batch_id: str
    tenant_id: str
    subject_id: str
    success: bool
    accepted_record_ids: frozenset[str] = frozenset()
    persisted_count: int = Field(default=0, ge=0)
    failure_code: Annotated[str, StringConstraints(max_length=64)] | None = None
    storage_version: Annotated[str, StringConstraints(max_length=64)] | None = None


class RecordSink(Protocol):
    """Consumer persistence: stage and durably commit a batch, then return an acknowledgment."""

    def persist(self, batch: RecordBatch) -> DurableAck: ...


def validate_ack(batch: RecordBatch, ack: object) -> DurableAck:
    """Raise HC-INT-002 unless ``ack`` is a successful acknowledgment of exactly ``batch``."""
    if not isinstance(ack, DurableAck):
        raise IntegrityError(code="HC-INT-002", details={"reason": "not_an_ack"})
    reasons = []
    if not ack.success:
        reasons.append("failure")
    if ack.batch_id != batch.batch_id:
        reasons.append("batch_mismatch")
    if (ack.tenant_id, ack.subject_id) != (batch.scope.tenant_id, batch.scope.subject_id):
        reasons.append("scope_mismatch")
    if ack.accepted_record_ids != batch.record_ids:
        reasons.append("record_set_mismatch")
    if ack.persisted_count != len(batch.records):
        reasons.append("count_mismatch")
    if reasons:
        raise IntegrityError(code="HC-INT-002", details={"reason": ",".join(reasons)})
    return ack


class InMemoryRecordSink:
    """Reference sink (tests, samples). Idempotent upsert by record ID within a scope.

    ``fail_next`` makes the next N persist calls raise; ``ack_mode`` produces bad acknowledgments
    for negative tests. This is not durable storage and proves nothing about consumer infrastructure.
    """

    def __init__(self) -> None:
        self._store: ScopedStore[CanonicalRecord] = ScopedStore()
        self.fail_next = 0
        self.ack_mode: str | None = None  # "failure" | "drop_one" | "wrong_batch" | "wrong_scope"
        self.calls = 0
        self._lock = threading.Lock()

    def _ctx(self, scope: RecordScope, source_id: str) -> RequestContext:
        from koras_health_connect.abstractions.contracts import Destination, Purpose

        return RequestContext(
            tenant_id=scope.tenant_id,
            subject_id=scope.subject_id,
            source_id=source_id,
            purpose=Purpose.SYNC,
            destination=Destination.CONSUMER_STORAGE,
        )

    def persist(self, batch: RecordBatch) -> DurableAck:
        with self._lock:
            self.calls += 1
            if self.fail_next > 0:
                self.fail_next -= 1
                raise OSError("synthetic storage failure")
            mode = self.ack_mode
        ctx = self._ctx(batch.scope, batch.source_id)
        if mode != "failure":
            for r in batch.records:
                self._store.put(ctx, r.record_id, r)
        ids = batch.record_ids
        if mode == "drop_one" and ids:
            ids = frozenset(sorted(ids)[1:])
        return DurableAck(
            batch_id="other" if mode == "wrong_batch" else batch.batch_id,
            tenant_id="other-tenant" if mode == "wrong_scope" else batch.scope.tenant_id,
            subject_id=batch.scope.subject_id,
            success=mode != "failure",
            accepted_record_ids=ids,
            persisted_count=len(ids),
        )

    def records(self, scope: RecordScope, source_id: str = "synthetic") -> list[CanonicalRecord]:
        return [r for _, r in self._store.items(self._ctx(scope, source_id))]

    def count(self, scope: RecordScope, source_id: str = "synthetic") -> int:
        return self._store.count(self._ctx(scope, source_id))


def batch_of(scope: RecordScope, source_id: str, records: Iterable[CanonicalRecord]) -> RecordBatch:
    return RecordBatch(scope=scope, source_id=source_id, records=tuple(records))
