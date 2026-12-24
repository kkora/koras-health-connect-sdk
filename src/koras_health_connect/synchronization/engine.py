"""Synchronization engine (HC-SDK-055 manual sync, HC-SDK-051 initial/historical import).

One run = authorize → read pages (with bounded retry) → validate quality → skip exact duplicates
→ detect identity conflicts and cross-source candidates → persist via the consumer ``RecordSink``
→ validate the durable ack → re-check authorization (revocation) and cancellation → advance the
checkpoint by compare-and-set. Any failure before the CAS leaves the checkpoint unchanged so the
batch is replayed; replay is idempotent. Results carry counts and codes only, never record data.
The engine starts no threads or schedulers; the consumer invokes it.
"""

from __future__ import annotations

import functools
import threading
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path

from koras_health_connect.abstractions.adapter import ReadQuery
from koras_health_connect.abstractions.contracts import (
    ContractModel,
    DataCategory,
    Destination,
    Operation,
    OperationOutcome,
    Purpose,
    RequestContext,
)
from koras_health_connect.core.cancellation import NEVER_CANCELLED, CancellationToken
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.errors import (
    AuthorizationError,
    ConcurrencyConflictError,
    CursorExpiredError,
    HealthConnectError,
    OperationCancelledError,
    PolicyDeniedError,
    translate_exception,
)
from koras_health_connect.models import CanonicalRecord
from koras_health_connect.models.base import QualityStatus
from koras_health_connect.normalization.quality import apply_quality, sanitize_samples
from koras_health_connect.privacy.audit import AuditAction
from koras_health_connect.privacy.engine import AccessDecision, denial_code
from koras_health_connect.synchronization.checkpoint import (
    Checkpoint,
    CheckpointKey,
    CheckpointStatus,
    CheckpointStore,
    RecordBatch,
    RecordSink,
    validate_ack,
)
from koras_health_connect.synchronization.conflict import ConflictKind, ConflictRegistry, differing_fields
from koras_health_connect.synchronization.dedup import DedupIndex, DuplicateCandidate, leaf_digests, record_digest
from koras_health_connect.synchronization.retry import RetryPolicy


class SyncMode(StrEnum):
    MANUAL = "manual"
    INITIAL = "initial"
    INCREMENTAL = "incremental"
    BACKFILL = "backfill"
    SCHEDULED = "scheduled"
    WEBHOOK = "webhook"
    FILE = "file"


class SyncRunStatus(StrEnum):
    COMPLETED = "completed"
    COMPLETED_WITH_CONFLICTS = "completed_with_conflicts"  # window done; conflicting versions retained for review
    PARTIAL = "partial"  # some batches committed, then a failure; resume from checkpoint
    FAILED = "failed"
    CANCELLED = "cancelled"
    DENIED = "denied"


class SyncResult(ContractModel):
    run_id: str
    mode: SyncMode
    status: SyncRunStatus
    pages: int = 0
    records_received: int = 0
    records_persisted: int = 0
    records_rejected: int = 0
    duplicates_skipped: int = 0
    duplicate_candidates: int = 0
    conflicts: int = 0
    retries: int = 0
    checkpoint_version: int | None = None
    checkpoint_status: CheckpointStatus | None = None
    error_code: str | None = None


class ResetPlan(ContractModel):
    required: bool
    resume_from: datetime | None  # where the next incremental run starts (watermark minus lookback); None = full
    records_committed: int
    discards_pending_progress: bool = False  # the interrupted run's progress is re-read, never trusted


class _Combined(CancellationToken):
    """Cancelled when either the caller's token or the revocation token is cancelled."""

    def __init__(self, *tokens: CancellationToken) -> None:
        super().__init__()
        self._tokens = tokens

    @property
    def cancelled(self) -> bool:
        return super().cancelled or any(t.cancelled for t in self._tokens)

    @property
    def reason(self) -> str | None:
        return next((t.reason for t in self._tokens if t.cancelled), None) or super().reason

    def raise_if_cancelled(self) -> None:
        if self.cancelled:
            raise OperationCancelledError(details={"reason": self.reason or "cancelled"})

    def wait(self, timeout: float) -> bool:
        import time

        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.cancelled:
                return True
            time.sleep(min(0.05, max(0.0, end - time.monotonic())))
        return self.cancelled


def _new_stats(*, pages: int) -> dict[str, int]:
    keys = ("received", "persisted", "rejected", "dups", "cands", "conflicts", "retries")
    return {"pages": pages, **dict.fromkeys(keys, 0)}


class SyncEngine:
    def __init__(
        self,
        sdk: HealthConnect,
        sink: RecordSink,
        checkpoints: CheckpointStore,
        *,
        dedup: DedupIndex | None = None,
        conflicts: ConflictRegistry | None = None,
        retry: RetryPolicy | None = None,
        max_pages: int = 10_000,
        incremental_lookback: timedelta = timedelta(days=3),
    ) -> None:
        if incremental_lookback < timedelta(0):
            raise ValueError("incremental_lookback must not be negative")
        self.sdk = sdk
        #: Incremental runs re-read this far below the committed watermark so late-arriving records (synced to
        #: the provider after newer ones) are still fetched; replays are deduplicated. Records arriving later
        #: than this need a backfill or full run (known limitation L-09).
        self.incremental_lookback = incremental_lookback
        self.sink = sink
        self.checkpoints = checkpoints
        self.dedup = dedup or DedupIndex()
        self.conflicts = conflicts or ConflictRegistry()
        self.retry = retry or RetryPolicy(sdk.config.retry)
        self.max_pages = max_pages
        self._candidates: dict[tuple[str, str], list[DuplicateCandidate]] = {}
        self._state_lock = threading.RLock()  # shared by purge and publication of derived state
        # Derived per-scope state is dropped when consent for a source is revoked.
        sdk.revocation.on_revoke(self._purge_scope)

    def _purge_scope(self, tenant_id: str, subject_id: str, source_id: str) -> None:
        with self._state_lock:
            self.dedup.purge(tenant_id, subject_id, source_id)
            self.conflicts.purge(tenant_id, subject_id, source_id)
            self._candidates.pop((tenant_id, subject_id), None)

    def purge_derived_state(self, tenant_id: str, subject_id: str, source_id: str) -> None:
        """Drop derived per-scope state (dedup index, retained conflicts, duplicate candidates) for a subject and
        source. Deletion handlers call this so a deletion receipt covers the engine's own state too."""
        self._purge_scope(tenant_id, subject_id, source_id)

    def _after_run(self, ctx: RequestContext, token: CancellationToken) -> None:
        """Release the revocation registration; if the run was stopped by revocation, purge any derived
        state that a concurrent step may have re-populated after the revocation listener ran."""
        self.sdk.revocation.release_operation(ctx.tenant_id, ctx.subject_id, ctx.source_id, token)
        if token.cancelled:  # only the revocation coordinator cancels this token
            self._purge_scope(ctx.tenant_id, ctx.subject_id, ctx.source_id)

    def candidates(self, ctx: RequestContext) -> list[DuplicateCandidate]:
        """Duplicate candidates recorded for the context's tenant and subject only."""
        return list(self._candidates.get((ctx.tenant_id, ctx.subject_id), []))

    # -- public ---------------------------------------------------------------------------------
    def run(
        self,
        ctx: RequestContext,
        query: ReadQuery,
        *,
        mode: SyncMode = SyncMode.MANUAL,
        cancel: CancellationToken = NEVER_CANCELLED,
        resume: bool = True,
        checkpoint_extra: str = "",
        max_pages: int | None = None,
    ) -> SyncResult:
        """Manual (HC-SDK-055) or initial/historical (HC-SDK-051) synchronization of one query.

        ``max_pages`` bounds this run below the engine limit (used for request quotas); a run that hits it
        stops PARTIAL with its checkpoint at the last acknowledged page.
        """
        if max_pages is not None and max_pages < 1:
            raise ValueError("max_pages must be at least 1")
        page_limit = self.max_pages if max_pages is None else min(max_pages, self.max_pages)
        self._require_sync_context(ctx)
        mode = SyncMode(mode)  # accept the enum value or its string form
        result = SyncResult(run_id=uuid.uuid4().hex, mode=mode, status=SyncRunStatus.FAILED)
        decision, denial = self._authorize(ctx, query.categories)
        if decision is None:
            return self._finish(ctx, result.model_copy(update={"status": SyncRunStatus.DENIED, "error_code": denial}))
        token = self.sdk.revocation.register_operation(
            ctx.tenant_id, ctx.subject_id, ctx.source_id, decision_issued_at=decision.issued_at
        )
        combined = _Combined(cancel, token)
        key = CheckpointKey.for_query(ctx, query, extra=checkpoint_extra)
        stats = _new_stats(pages=0)
        cp = self.checkpoints.get(key)
        if cp is not None and cp.status is CheckpointStatus.RESET_REQUIRED:
            return self._finish(
                ctx,
                result.model_copy(
                    update={
                        "status": SyncRunStatus.FAILED,
                        "error_code": "HC-VAL-006",
                        "checkpoint_version": cp.version,
                        "checkpoint_status": cp.status,
                    }
                ),
            )
        q = query
        if resume and cp is not None and cp.status is CheckpointStatus.ACTIVE and cp.cursor is not None:
            q = query.model_copy(update={"cursor": cp.cursor})
        elif mode is SyncMode.INCREMENTAL and cp is not None and cp.high_watermark is not None and query.start is None:
            # Incremental: from the committed watermark minus the lookback (inclusive; replay is deduplicated).
            q = query.model_copy(update={"start": self._incremental_start(cp)})
        if q.cursor is None:
            cutoff = self.history_cutoff(ctx, query.categories)
            if cutoff is not None and (q.start is None or q.start < cutoff):
                q = q.model_copy(update={"start": cutoff})  # never request beyond the provider's history window
        base_query = q
        try:
            while stats["pages"] < page_limit:
                combined.raise_if_cancelled()
                outcome = self.retry.call(functools.partial(self.sdk.read_page, ctx, q, combined), combined)
                page = outcome.value
                stats["retries"] += outcome.retries
                stats["pages"] += 1
                stats["received"] += len(page.records)
                accepted, cands = self._prepare(ctx, list(page.records), stats)
                self._ensure_still_authorized(ctx, decision, combined)  # never write after revocation
                self._persist(ctx, accepted, stats, cands)
                self._ensure_still_authorized(ctx, decision, combined)
                cp = self._advance(key, cp, page.next_cursor, page.complete, accepted, stats)
                if page.complete:
                    break
                q = base_query.model_copy(update={"cursor": page.next_cursor})
            done = cp is not None and cp.status is CheckpointStatus.COMPLETE
            if not done:
                status = SyncRunStatus.PARTIAL
            elif stats["conflicts"]:
                status = SyncRunStatus.COMPLETED_WITH_CONFLICTS
            else:
                status = SyncRunStatus.COMPLETED
            code = None if done else "HC-VAL-002"
        except OperationCancelledError as err:
            status, code = SyncRunStatus.CANCELLED, err.code
        except CursorExpiredError as err:
            self._mark_reset_required(key)
            status, code = SyncRunStatus.FAILED, err.code
        except HealthConnectError as err:
            status = SyncRunStatus.PARTIAL if stats["persisted"] else SyncRunStatus.FAILED
            if isinstance(err, PolicyDeniedError) and not stats["persisted"]:
                status = SyncRunStatus.DENIED
            code = err.code
        except Exception as exc:  # noqa: BLE001 - surface as typed, value-free result
            status = SyncRunStatus.PARTIAL if stats["persisted"] else SyncRunStatus.FAILED
            code = translate_exception(exc, correlation_id=ctx.correlation_id).code
        finally:
            self._after_run(ctx, token)
        final = self.checkpoints.get(key)
        return self._finish(
            ctx,
            result.model_copy(
                update={
                    "status": status,
                    "error_code": code,
                    "pages": stats["pages"],
                    "records_received": stats["received"],
                    "records_persisted": stats["persisted"],
                    "records_rejected": stats["rejected"],
                    "duplicates_skipped": stats["dups"],
                    "duplicate_candidates": stats["cands"],
                    "conflicts": stats["conflicts"],
                    "retries": stats["retries"],
                    "checkpoint_version": final.version if final else None,
                    "checkpoint_status": final.status if final else None,
                }
            ),
        )

    def import_files(
        self,
        ctx: RequestContext,
        files: Sequence[bytes | Path],
        *,
        root: str | Path | None = None,
        mapping: object | None = None,
        cancel: CancellationToken = NEVER_CANCELLED,
    ) -> list[SyncResult]:
        """Initial/historical import of authorized offline files (HC-SDK-051). One batch per file;
        each file's checkpoint (keyed by content fingerprint) is completed only after its ack."""
        from koras_health_connect.file_import import import_file

        self._require_sync_context(ctx)
        results: list[SyncResult] = []
        for item in files:
            result = SyncResult(run_id=uuid.uuid4().hex, mode=SyncMode.FILE, status=SyncRunStatus.FAILED)
            stats = _new_stats(pages=1)
            try:
                cancel.raise_if_cancelled()
                imported = (
                    import_file(ctx, data=item, limits=self.sdk.config.file_limits, mapping=mapping)
                    if isinstance(item, (bytes, bytearray))
                    else import_file(ctx, path=item, root=root, limits=self.sdk.config.file_limits, mapping=mapping)
                )
                cats = frozenset(c for r in imported.records for c in r.required_categories) or frozenset(
                    {DataCategory.ACTIVITY}
                )
                decision, denial = self._authorize(ctx, cats)
                if decision is None:
                    results.append(
                        self._finish(
                            ctx,
                            result.model_copy(update={"status": SyncRunStatus.DENIED, "error_code": denial}),
                        )
                    )
                    continue
                stats["received"] = len(imported.records) + imported.rejected
                stats["rejected"] = imported.rejected
                token = self.sdk.revocation.register_operation(
                    ctx.tenant_id, ctx.subject_id, ctx.source_id, decision_issued_at=decision.issued_at
                )
                combined = _Combined(cancel, token)
                try:
                    accepted, cands = self._prepare(ctx, list(imported.records), stats, quality_checked=True)
                    self._ensure_still_authorized(ctx, decision, combined)  # never write after revocation
                    self._persist(ctx, accepted, stats, cands)
                    self._ensure_still_authorized(ctx, decision, combined)
                    key = CheckpointKey(
                        tenant_id=ctx.tenant_id,
                        subject_id=ctx.subject_id,
                        source_id=ctx.source_id,
                        connection_id=ctx.connection_id,
                        query_fingerprint=imported.file_fingerprint[7:39],
                    )
                    cp = self._advance(key, self.checkpoints.get(key), None, True, accepted, stats)
                finally:
                    self._after_run(ctx, token)
                results.append(
                    self._finish(
                        ctx,
                        result.model_copy(
                            update={
                                "status": SyncRunStatus.COMPLETED_WITH_CONFLICTS
                                if stats["conflicts"]
                                else SyncRunStatus.COMPLETED,
                                "records_received": stats["received"],
                                "records_persisted": stats["persisted"],
                                "records_rejected": stats["rejected"],
                                "duplicates_skipped": stats["dups"],
                                "duplicate_candidates": stats["cands"],
                                "conflicts": stats["conflicts"],
                                "pages": 1,
                                "checkpoint_version": cp.version,
                                "checkpoint_status": cp.status,
                            }
                        ),
                    )
                )
            except OperationCancelledError as err:
                results.append(
                    self._finish(
                        ctx,
                        result.model_copy(
                            update={
                                "status": SyncRunStatus.CANCELLED,
                                "error_code": err.code,
                                "records_persisted": stats["persisted"],
                            }
                        ),
                    )
                )
            except HealthConnectError as err:
                results.append(
                    self._finish(
                        ctx,
                        result.model_copy(
                            update={
                                "status": SyncRunStatus.FAILED,
                                "error_code": err.code,
                                "records_received": stats["received"],
                            }
                        ),
                    )
                )
            except Exception as exc:  # noqa: BLE001 - one bad file never aborts the batch
                code = translate_exception(exc, correlation_id=ctx.correlation_id).code
                results.append(
                    self._finish(
                        ctx,
                        result.model_copy(
                            update={
                                "status": SyncRunStatus.FAILED,
                                "error_code": code,
                                "records_received": stats["received"],
                                "records_persisted": stats["persisted"],
                            }
                        ),
                    )
                )
        return results

    # -- steps ----------------------------------------------------------------------------------
    @staticmethod
    def _require_sync_context(ctx: RequestContext) -> None:
        if not isinstance(ctx, RequestContext):
            raise AuthorizationError("A RequestContext is required.")
        if ctx.purpose is not Purpose.SYNC or ctx.destination is not Destination.CONSUMER_STORAGE:
            raise AuthorizationError("Synchronization requires a sync-purpose, consumer-storage context.")

    def _authorize(
        self, ctx: RequestContext, categories: frozenset[DataCategory]
    ) -> tuple[AccessDecision | None, str | None]:
        decision = self.sdk.engine.decide(ctx, Operation.STORE, categories)
        self.sdk.audit.record(
            ctx,
            AuditAction.POLICY_DECISION,
            OperationOutcome.SUCCESS if decision.allowed else OperationOutcome.DENIED,
            decision=decision,
        )
        if not decision.allowed:
            return None, denial_code(decision)
        return decision, None

    def _prepare(
        self,
        ctx: RequestContext,
        records: list[CanonicalRecord],
        stats: dict[str, int],
        *,
        quality_checked: bool = False,
    ) -> tuple[list[CanonicalRecord], list[DuplicateCandidate]]:
        """Return records to persist and duplicate candidates to publish *after* a successful ack."""
        accepted: list[CanonicalRecord] = []
        pending: list[DuplicateCandidate] = []
        seen: dict[str, CanonicalRecord] = {}
        for record in records:
            checked = record if quality_checked else apply_quality(sanitize_samples(record)[0])
            if checked.quality.status is QualityStatus.INVALID:
                stats["rejected"] += 1
                continue
            prior = seen.get(checked.record_id)
            if prior is not None:
                if record_digest(prior) == record_digest(checked):
                    stats["dups"] += 1
                else:  # same identity twice in one batch with different content: never silently dropped
                    self.conflicts.record(
                        ctx,
                        ConflictKind.SAME_IDENTITY_DIFFERENT_CONTENT,
                        (checked.record_id,),
                        (checked.provenance.source_id,),
                        differing_fields(leaf_digests(prior), leaf_digests(checked)),
                        incoming=checked,
                    )
                    stats["conflicts"] += 1
                continue
            if self.dedup.is_exact_duplicate(ctx, checked):
                stats["dups"] += 1
                continue
            existing = self.dedup.lookup(ctx, checked)
            if existing is not None:  # same identity and version, different content: retained, not overwritten
                self.conflicts.record(
                    ctx,
                    ConflictKind.SAME_IDENTITY_DIFFERENT_CONTENT,
                    (checked.record_id,),
                    (checked.provenance.source_id,),
                    differing_fields(existing[1], leaf_digests(checked)),
                    incoming=checked,
                )
                stats["conflicts"] += 1
                continue
            with self._state_lock:
                cands = self.dedup.candidates(ctx, checked)
            pending.extend(cands)
            stats["cands"] += len(cands)
            seen[checked.record_id] = checked
            accepted.append(checked)
        return accepted, pending

    def _mark_reset_required(self, key: CheckpointKey) -> None:
        cp = self.checkpoints.get(key)
        new = Checkpoint(
            key=key,
            version=(cp.version if cp else 0) + 1,
            cursor=None,
            status=CheckpointStatus.RESET_REQUIRED,
            committed_at=self.sdk.clock.now(),
            records_committed=cp.records_committed if cp else 0,
            high_watermark=cp.high_watermark if cp else None,
            pending_watermark=cp.pending_watermark if cp else None,
        )
        self.checkpoints.compare_and_set(key, cp.version if cp else None, new)

    def history_cutoff(self, ctx: RequestContext, categories: frozenset[DataCategory]) -> datetime | None:
        """Earliest instant the source declares readable for these categories (most restrictive capability)."""
        entry = self.sdk.registry.entry(ctx.source_id)
        if entry is None:
            return None
        days = [
            c.history_days
            for c in entry.descriptor.capabilities
            if c.category in categories and c.history_days is not None
        ]
        return self.sdk.clock.now() - timedelta(days=min(days)) if days else None

    def _incremental_start(self, cp: Checkpoint | None) -> datetime | None:
        if cp is None or cp.high_watermark is None:
            return None
        return cp.high_watermark - self.incremental_lookback

    def reset_plan(self, ctx: RequestContext, query: ReadQuery, *, checkpoint_extra: str = "") -> ResetPlan:
        """Describe what an explicit reset would do: drop the cursor and the interrupted run's progress, and
        resume incremental reads from the last *completed* watermark minus the lookback."""
        self._require_sync_context(ctx)
        decision, denial = self._authorize(ctx, query.categories)
        if decision is None:
            raise PolicyDeniedError(code=denial or "HC-POL-001")
        key = CheckpointKey.for_query(ctx, query, extra=checkpoint_extra)
        cp = self.checkpoints.get(key)
        return ResetPlan(
            required=cp is not None and cp.status is CheckpointStatus.RESET_REQUIRED,
            resume_from=self._incremental_start(cp),
            records_committed=cp.records_committed if cp else 0,
            discards_pending_progress=cp is not None and cp.pending_watermark is not None,
        )

    def reset(self, ctx: RequestContext, query: ReadQuery, *, checkpoint_extra: str = "") -> Checkpoint:
        """Explicitly accept the reset plan (authorized and audited): clear the cursor and the interrupted run's
        progress, keep only the last completed watermark (CAS). Nothing already persisted is deleted."""
        self._require_sync_context(ctx)
        decision, denial = self._authorize(ctx, query.categories)
        if decision is None:
            raise PolicyDeniedError(code=denial or "HC-POL-001")
        key = CheckpointKey.for_query(ctx, query, extra=checkpoint_extra)
        cp = self.checkpoints.get(key)
        if cp is None or cp.status is not CheckpointStatus.RESET_REQUIRED:
            raise ConcurrencyConflictError("No reset is pending for this query.")
        new = cp.validated_copy(
            version=cp.version + 1,
            cursor=None,
            status=CheckpointStatus.COMPLETE,
            committed_at=self.sdk.clock.now(),
            pending_watermark=None,
        )
        # Audit first: the audit logger is fail-closed, so an unavailable sink blocks the reset itself.
        self.sdk.audit.record(ctx, AuditAction.CHECKPOINT_RESET, OperationOutcome.SUCCESS, decision=decision)
        if not self.checkpoints.compare_and_set(key, cp.version, new):
            self.sdk.audit.record(ctx, AuditAction.CHECKPOINT_RESET, OperationOutcome.FAILED, decision=decision)
            raise ConcurrencyConflictError("Checkpoint changed concurrently.")
        return new

    def accept_conflict(self, ctx: RequestContext, conflict_id: str) -> SyncResult:
        """Explicitly persist the retained incoming version of a conflict (consumer decision).

        The record must belong to the context's tenant, subject *and* source; authorization is re-checked
        before and after the write and the operation is registered for revocation like any sync run.
        """
        from koras_health_connect.core.errors import NotFoundError

        self._require_sync_context(ctx)
        record = self.conflicts.incoming(ctx, conflict_id)
        if (
            not isinstance(record, CanonicalRecord)
            or record.provenance.source_id != ctx.source_id
            or (record.scope.tenant_id, record.scope.subject_id) != (ctx.tenant_id, ctx.subject_id)
        ):
            raise NotFoundError()
        result = SyncResult(run_id=uuid.uuid4().hex, mode=SyncMode.MANUAL, status=SyncRunStatus.FAILED)
        decision, code = self._authorize(ctx, record.required_categories)
        if decision is None:
            return self._finish(ctx, result.model_copy(update={"status": SyncRunStatus.DENIED, "error_code": code}))
        token = self.sdk.revocation.register_operation(
            ctx.tenant_id, ctx.subject_id, ctx.source_id, decision_issued_at=decision.issued_at
        )
        combined = _Combined(token)
        stats = _new_stats(pages=0)
        try:
            self._ensure_still_authorized(ctx, decision, combined)
            self._persist(ctx, [record], stats, [])
            self._ensure_still_authorized(ctx, decision, combined)
            self.conflicts.mark_resolved(
                ctx, conflict_id, preferred_record_id=record.record_id, reason="accepted_incoming"
            )
        except OperationCancelledError as err:
            return self._finish(
                ctx,
                result.model_copy(
                    update={
                        "status": SyncRunStatus.CANCELLED,
                        "error_code": err.code,
                        "records_persisted": stats["persisted"],
                    }
                ),
            )
        finally:
            self._after_run(ctx, token)
        return self._finish(
            ctx, result.model_copy(update={"status": SyncRunStatus.COMPLETED, "records_persisted": stats["persisted"]})
        )

    def _persist(
        self,
        ctx: RequestContext,
        accepted: list[CanonicalRecord],
        stats: dict[str, int],
        candidates: list[DuplicateCandidate],
    ) -> None:
        if not accepted:
            return
        batch = RecordBatch(scope=ctx.scope, source_id=ctx.source_id, records=tuple(accepted))
        try:
            ack = self.sink.persist(batch)
        except HealthConnectError:
            raise
        except Exception as exc:
            raise translate_exception(exc, correlation_id=ctx.correlation_id) from exc
        validate_ack(batch, ack)
        with self._state_lock:
            self.dedup.commit(ctx, accepted)
            if candidates:  # published only after the batch is durably acknowledged
                self._candidates.setdefault((ctx.tenant_id, ctx.subject_id), []).extend(candidates)
        stats["persisted"] += len(accepted)
        self.sdk.audit.record(ctx, AuditAction.RECORDS_PERSISTED, OperationOutcome.SUCCESS, record_count=len(accepted))

    def _ensure_still_authorized(
        self, ctx: RequestContext, decision: AccessDecision, cancel: CancellationToken
    ) -> None:
        cancel.raise_if_cancelled()
        if not self.sdk.engine.recheck(decision, ctx):
            # Re-decide for a fresh decision if the original merely expired (long runs); deny on revocation.
            fresh = self.sdk.engine.decide(ctx, Operation.STORE, decision.categories)
            if not fresh.allowed:
                self.sdk.audit.record(ctx, AuditAction.CHECKPOINT_REJECTED, OperationOutcome.DENIED, decision=fresh)
                raise OperationCancelledError(details={"reason": "authorization_revoked"})

    def _advance(
        self,
        key: CheckpointKey,
        cp: Checkpoint | None,
        cursor: object,
        complete: bool,
        accepted: list[CanonicalRecord],
        stats: dict[str, int],
    ) -> Checkpoint:
        now = self.sdk.clock.now()
        progress: datetime | None = cp.pending_watermark if cp else None
        for r in accepted:
            if progress is None or r.interval.start.utc > progress:
                progress = r.interval.start.utc
        watermark: datetime | None = cp.high_watermark if cp else None
        if complete and progress is not None and (watermark is None or progress > watermark):
            watermark = progress
        new = Checkpoint(
            key=key,
            version=(cp.version if cp else 0) + 1,
            cursor=None if complete else cursor,
            status=CheckpointStatus.COMPLETE if complete else CheckpointStatus.ACTIVE,
            committed_at=now,
            records_committed=(cp.records_committed if cp else 0) + len(accepted),
            high_watermark=watermark,
            pending_watermark=None if complete else progress,
        )
        if not self.checkpoints.compare_and_set(key, cp.version if cp else None, new):
            raise ConcurrencyConflictError("Checkpoint changed concurrently; batch will be replayed.")
        return new

    def _finish(self, ctx: RequestContext, result: SyncResult) -> SyncResult:
        outcome = {
            SyncRunStatus.COMPLETED: OperationOutcome.SUCCESS,
            SyncRunStatus.PARTIAL: OperationOutcome.PARTIAL,
            SyncRunStatus.DENIED: OperationOutcome.DENIED,
            SyncRunStatus.CANCELLED: OperationOutcome.CANCELLED,
        }.get(result.status, OperationOutcome.FAILED)
        self.sdk.telemetry.emit(
            "sync.run",
            outcome,
            error_code=result.error_code,
            records=result.records_persisted,
            pages=result.pages,
            duplicates=result.duplicates_skipped,
            operation=result.mode.value,
        )
        return result
