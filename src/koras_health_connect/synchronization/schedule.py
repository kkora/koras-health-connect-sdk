"""Schedule-safe invocation and historical backfill (HC-SDK-054, HC-SDK-059).

``ScheduledSync`` is what a consumer's own scheduler calls: it serializes runs for the same scope
through a ``ScopeLock`` (concurrent invocations are skipped, not doubled), re-checks authorization
through the engine and starts nothing by itself (no threads, timers or services).

``BackfillPlanner``/``run_backfill`` execute an explicit bounded historical range as independent
windows. Each window has its own checkpoint (resumable, deduplicated on replay), the plan is
limited by the source's declared history window and a request quota, and cancellation or denial
stops the remaining windows.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta
from typing import Protocol

from koras_health_connect.abstractions.adapter import ReadQuery
from koras_health_connect.abstractions.contracts import ContractModel, RequestContext
from koras_health_connect.core.cancellation import NEVER_CANCELLED, CancellationToken
from koras_health_connect.core.errors import ContractValidationError
from koras_health_connect.synchronization.engine import SyncEngine, SyncMode, SyncResult, SyncRunStatus


class ScopeLock(Protocol):
    def acquire(self, key: str, ttl_seconds: float) -> bool: ...

    def release(self, key: str) -> None: ...


class InMemoryScopeLock:
    """Reference lock with expiry (tests, single-process samples). Consumers use their own distributed lock."""

    def __init__(self) -> None:
        self._held: dict[str, float] = {}
        self._lock = threading.Lock()

    def acquire(self, key: str, ttl_seconds: float) -> bool:
        now = time.monotonic()
        with self._lock:
            expiry = self._held.get(key)
            if expiry is not None and expiry > now:
                return False
            self._held[key] = now + ttl_seconds
            return True

    def release(self, key: str) -> None:
        with self._lock:
            self._held.pop(key, None)


class ScheduledRun(ContractModel):
    skipped: bool
    reason: str | None = None
    result: SyncResult | None = None


class ScheduledSync:
    def __init__(self, engine: SyncEngine, lock: ScopeLock, *, ttl_seconds: float = 900.0) -> None:
        self._engine = engine
        self._lock = lock
        self._ttl = ttl_seconds

    @staticmethod
    def lock_key(ctx: RequestContext) -> str:
        import hashlib

        raw = "\x1f".join((ctx.tenant_id, ctx.subject_id, ctx.source_id, ctx.connection_id or ""))
        return "sched_" + hashlib.sha256(raw.encode()).hexdigest()[:32]

    def run_due(
        self, ctx: RequestContext, query: ReadQuery, cancel: CancellationToken = NEVER_CANCELLED
    ) -> ScheduledRun:
        key = self.lock_key(ctx)
        try:
            acquired = self._lock.acquire(key, self._ttl)
        except Exception:  # noqa: BLE001 - lock failure: skip safely rather than risk a double run
            return ScheduledRun(skipped=True, reason="lock_unavailable")
        if not acquired:
            return ScheduledRun(skipped=True, reason="already_running")
        try:
            return ScheduledRun(
                skipped=False, result=self._engine.run(ctx, query, mode=SyncMode.SCHEDULED, cancel=cancel)
            )
        finally:
            self._lock.release(key)


class BackfillWindow(ContractModel):
    index: int
    start: datetime
    end: datetime

    @property
    def checkpoint_extra(self) -> str:
        return f"backfill:{self.start.isoformat()}:{self.end.isoformat()}"


class BackfillPlanner:
    def __init__(self, *, window_days: int = 7, max_windows: int = 520) -> None:
        if window_days < 1 or max_windows < 1:
            raise ContractValidationError("Invalid backfill plan bounds.")
        self.window = timedelta(days=window_days)
        self.max_windows = max_windows

    def plan(self, start: datetime, end: datetime, *, now: datetime, history_days: int | None) -> list[BackfillWindow]:
        if start.tzinfo is None or end.tzinfo is None or end <= start:
            raise ContractValidationError("Backfill range must be timezone-aware and non-empty.")
        if history_days is not None:
            start = max(start, now - timedelta(days=history_days))  # never request beyond provider history rights
        if end <= start:
            return []
        windows: list[BackfillWindow] = []
        cur = start
        while cur < end:
            if len(windows) >= self.max_windows:
                raise ContractValidationError("Backfill range exceeds the window limit.", code="HC-VAL-002")
            nxt = min(cur + self.window, end)
            windows.append(BackfillWindow(index=len(windows), start=cur, end=nxt))
            cur = nxt
        return windows


class BackfillResult(ContractModel):
    windows_planned: int
    windows_completed: int
    stopped_reason: str | None = None
    results: tuple[SyncResult, ...] = ()


def run_backfill(
    engine: SyncEngine,
    ctx: RequestContext,
    base: ReadQuery,
    windows: list[BackfillWindow],
    *,
    max_requests: int | None = None,
    cancel: CancellationToken = NEVER_CANCELLED,
) -> BackfillResult:
    results: list[SyncResult] = []
    used = 0
    stopped: str | None = None
    for w in windows:
        if cancel.cancelled:
            stopped = "cancelled"
            break
        if max_requests is not None and used >= max_requests:
            stopped = "quota_exhausted"
            break
        q = base.model_copy(update={"start": w.start, "end": w.end, "cursor": None})
        r = engine.run(ctx, q, mode=SyncMode.BACKFILL, cancel=cancel, checkpoint_extra=w.checkpoint_extra)
        used += max(1, r.pages)
        results.append(r)
        if r.status in (SyncRunStatus.DENIED, SyncRunStatus.CANCELLED):
            stopped = r.status.value
            break
        if r.status in (SyncRunStatus.FAILED, SyncRunStatus.PARTIAL):
            stopped = "window_failed"
            break
    done = sum(1 for r in results if r.status in (SyncRunStatus.COMPLETED, SyncRunStatus.COMPLETED_WITH_CONFLICTS))
    return BackfillResult(
        windows_planned=len(windows), windows_completed=done, stopped_reason=stopped, results=tuple(results)
    )
