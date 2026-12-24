"""Schedule-safe invocation and historical backfill (HC-SDK-054, HC-SDK-059).

``ScheduledSync`` is what a consumer's own scheduler calls: it serializes runs for the same scope
through a ``ScopeLock`` lease (concurrent invocations are skipped, not doubled; the lease is owner-checked and
renewed between pages, and a run that loses it is cancelled). A single page that takes longer than the TTL
can still outlive its lease, so choose a TTL well above the slowest page. It re-checks authorization
through the engine and starts nothing by itself (no threads, timers or services).

``BackfillPlanner``/``run_backfill`` execute an explicit bounded historical range as independent
windows. Each window has its own checkpoint (resumable, deduplicated on replay), the plan is
limited by the source's declared history window and a request quota, and cancellation or denial
stops the remaining windows.
"""

from __future__ import annotations

import contextlib
import secrets
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Protocol

from koras_health_connect.abstractions.adapter import ReadQuery
from koras_health_connect.abstractions.contracts import ContractModel, RequestContext
from koras_health_connect.core.cancellation import NEVER_CANCELLED, CancellationToken
from koras_health_connect.core.errors import ContractValidationError, OperationCancelledError
from koras_health_connect.synchronization.engine import SyncEngine, SyncMode, SyncResult, SyncRunStatus


class ScopeLock(Protocol):
    """A lease. ``acquire`` returns an owner token (None if held); ``renew`` and ``release`` act only for the
    current owner (compare-and-set / compare-and-delete), so an expired holder can never free a newer lease."""

    def acquire(self, key: str, ttl_seconds: float) -> str | None: ...

    def renew(self, key: str, token: str, ttl_seconds: float) -> bool: ...

    def release(self, key: str, token: str) -> None: ...


class InMemoryScopeLock:
    """Reference lease with expiry (tests, single-process samples). Consumers use their own distributed lock."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._held: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()
        self._clock = clock

    def acquire(self, key: str, ttl_seconds: float) -> str | None:
        now = self._clock()
        with self._lock:
            held = self._held.get(key)
            if held is not None and held[1] > now:
                return None
            token = secrets.token_hex(16)
            self._held[key] = (token, now + ttl_seconds)
            return token

    def renew(self, key: str, token: str, ttl_seconds: float) -> bool:
        now = self._clock()
        with self._lock:
            held = self._held.get(key)
            if held is None or held[0] != token or held[1] <= now:
                return False
            self._held[key] = (token, now + ttl_seconds)
            return True

    def release(self, key: str, token: str) -> None:
        with self._lock:
            held = self._held.get(key)
            if held is not None and held[0] == token:
                del self._held[key]


class _LeaseToken(CancellationToken):
    """Renews the lease whenever the engine checks for cancellation (between pages and retries) once a third
    of the TTL has passed; a failed renewal cancels the run, so it can never overlap a newer lease holder."""

    def __init__(
        self, outer: CancellationToken, lock: ScopeLock, key: str, token: str, ttl: float, clock: Callable[[], float]
    ) -> None:
        super().__init__()
        self._outer, self._lock_, self._key, self._token, self._ttl, self._clock = outer, lock, key, token, ttl, clock
        self._renewed_at = clock()

    @property
    def cancelled(self) -> bool:
        if super().cancelled or self._outer.cancelled:
            return True
        if self._clock() - self._renewed_at >= self._ttl / 3:
            try:
                ok = self._lock_.renew(self._key, self._token, self._ttl)
            except Exception:  # noqa: BLE001 - cannot prove ownership: stop
                ok = False
            if not ok:
                self.cancel("lease_lost")
                return True
            self._renewed_at = self._clock()
        return False

    @property
    def reason(self) -> str | None:
        return self._outer.reason if self._outer.cancelled else super().reason

    def raise_if_cancelled(self) -> None:
        if self.cancelled:
            raise OperationCancelledError(details={"reason": self.reason or "cancelled"})

    def wait(self, timeout: float) -> bool:
        end = self._clock() + timeout
        while self._clock() < end:
            if self.cancelled:
                return True
            time.sleep(min(0.05, max(0.0, end - self._clock())))
        return self.cancelled


class ScheduledRun(ContractModel):
    skipped: bool
    reason: str | None = None
    result: SyncResult | None = None


class ScheduledSync:
    def __init__(
        self,
        engine: SyncEngine,
        lock: ScopeLock,
        *,
        ttl_seconds: float = 900.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        self._engine = engine
        self._lock = lock
        self._ttl = ttl_seconds
        self._clock = clock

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
            owner = self._lock.acquire(key, self._ttl)
        except Exception:  # noqa: BLE001 - lock failure: skip safely rather than risk a double run
            return ScheduledRun(skipped=True, reason="lock_unavailable")
        if not owner:
            return ScheduledRun(skipped=True, reason="already_running")
        lease = _LeaseToken(cancel, self._lock, key, owner, self._ttl, self._clock)
        try:
            return ScheduledRun(
                skipped=False, result=self._engine.run(ctx, query, mode=SyncMode.SCHEDULED, cancel=lease)
            )
        finally:
            with contextlib.suppress(Exception):  # a failed release just lets the lease expire
                self._lock.release(key, owner)  # compare-and-delete: never frees another holder's lease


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
    windows_outside_history: int = 0  # skipped, never requested: older than the source's declared history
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
    """Run planned windows in order. Windows are clipped to the source's declared history window, and
    ``max_requests`` bounds the total pages requested, including within a window."""
    results: list[SyncResult] = []
    used = 0
    stopped: str | None = None
    cutoff = engine.history_cutoff(ctx, base.categories)
    outside = 0
    for w in windows:
        if cancel.cancelled:
            stopped = "cancelled"
            break
        if max_requests is not None and used >= max_requests:
            stopped = "quota_exhausted"
            break
        if cutoff is not None and w.end <= cutoff:
            outside += 1
            continue  # entirely outside the provider's history window: never requested, but reported
        q = base.model_copy(update={"start": w.start, "end": w.end, "cursor": None})
        remaining = None if max_requests is None else max_requests - used
        r = engine.run(
            ctx, q, mode=SyncMode.BACKFILL, cancel=cancel, checkpoint_extra=w.checkpoint_extra, max_pages=remaining
        )
        used += max(1, r.pages)
        results.append(r)
        if max_requests is not None and used >= max_requests and r.status is SyncRunStatus.PARTIAL:
            stopped = "quota_exhausted"
            break
        if r.status in (SyncRunStatus.DENIED, SyncRunStatus.CANCELLED):
            stopped = r.status.value
            break
        if r.status in (SyncRunStatus.FAILED, SyncRunStatus.PARTIAL):
            stopped = "window_failed"
            break
    done = sum(1 for r in results if r.status in (SyncRunStatus.COMPLETED, SyncRunStatus.COMPLETED_WITH_CONFLICTS))
    return BackfillResult(
        windows_planned=len(windows),
        windows_completed=done,
        windows_outside_history=outside,
        stopped_reason=stopped,
        results=tuple(results),
    )
