import threading

import pytest

from koras_health_connect.abstractions.adapter import ReadQuery
from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.synchronization.schedule import InMemoryScopeLock, ScheduledSync
from tests.support.factories import ctx
from tests.unit.sync.helpers import engine

pytestmark = pytest.mark.feature("HC-SDK-054")
Q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=5)


def test_overlapping_invocations_serialized_not_doubled():
    eng, sink, *_ = engine(days=10)
    sched = ScheduledSync(eng, InMemoryScopeLock())
    gate, release = threading.Event(), threading.Event()
    real = sink.persist

    def slow(batch):
        gate.set()
        release.wait(5)
        return real(batch)

    sink.persist = slow
    first = []
    t = threading.Thread(target=lambda: first.append(sched.run_due(ctx(), Q)))
    t.start()
    gate.wait(5)
    second = sched.run_due(ctx(), Q)
    release.set()
    t.join()
    assert second.skipped and second.reason == "already_running"
    assert first[0].result.status.value == "completed" and sink.count(ctx().scope) == 10


def test_lock_failure_skips_safely_and_no_scheduler_started():
    class Broken:
        def acquire(self, key, ttl):
            raise OSError("lock service down")

        def release(self, key):
            pass

    eng, sink, *_ = engine()
    before = threading.active_count()
    r = ScheduledSync(eng, Broken()).run_due(ctx(), Q)
    assert r.skipped and r.reason == "lock_unavailable" and sink.calls == 0 and threading.active_count() == before


def test_revoked_grant_interrupts_next_work_unit_and_cancellation():
    from koras_health_connect.core.cancellation import CancellationToken

    eng, sink, store, sdk, _ = engine(days=4)
    sched = ScheduledSync(eng, InMemoryScopeLock())
    sdk.revocation.revoke("tenant-a", "subject-1", "g1")
    assert sched.run_due(ctx(), Q).result.status.value == "denied"
    t = CancellationToken()
    t.cancel()
    eng2, *_ = engine()
    assert ScheduledSync(eng2, InMemoryScopeLock()).run_due(ctx(), Q, t).result.status.value == "cancelled"


# --- W3/W4 independent review H3: leases are owner-checked and renewed, so runs never overlap ---
class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_expired_holder_cannot_release_a_newer_lease():
    clock = FakeClock()
    lock = InMemoryScopeLock(clock)
    a = lock.acquire("k", 10)
    clock.t = 11
    b = lock.acquire("k", 10)
    assert a and b and a != b
    lock.release("k", a)  # stale owner: no effect
    assert lock.acquire("k", 10) is None
    assert not lock.renew("k", a, 10) and lock.renew("k", b, 10)
    lock.release("k", b)
    assert lock.acquire("k", 10)


def test_long_run_renews_its_lease_so_a_second_invocation_is_still_skipped():
    clock = FakeClock()
    lock = InMemoryScopeLock(clock)
    eng, sink, *_ = engine(days=10)
    sched = ScheduledSync(eng, lock, ttl_seconds=30, clock=clock)
    overlapping = []
    real = sink.persist

    def slow(batch):
        clock.t += 25  # each page takes most of the TTL; the total far exceeds it
        overlapping.append(sched.run_due(ctx(), Q))
        return real(batch)

    sink.persist = slow
    first = sched.run_due(ctx(), Q)
    assert first.result.status.value == "completed" and sink.count(ctx().scope) == 10
    assert overlapping and all(r.skipped and r.reason == "already_running" for r in overlapping)


def test_lost_lease_stops_the_run():
    clock = FakeClock()

    class Losing(InMemoryScopeLock):
        def renew(self, key, token, ttl_seconds):
            return False

    eng, sink, *_ = engine(days=10)
    sched = ScheduledSync(eng, Losing(clock), ttl_seconds=30, clock=clock)
    real = sink.persist

    def slow(batch):
        clock.t += 25
        return real(batch)

    sink.persist = slow
    r = sched.run_due(ctx(), Q)
    assert r.result.status.value == "cancelled" and sink.count(ctx().scope) < 10
