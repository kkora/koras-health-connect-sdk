import threading

import pytest

from koras_health_connect.abstractions.contracts import DataCategory, Operation
from koras_health_connect.core.cancellation import CancellationToken
from koras_health_connect.core.errors import NotFoundError, OperationCancelledError
from koras_health_connect.privacy.revocation import CleanupStatus, RevocationCoordinator
from tests.support.factories import ctx, grant, make_engine

pytestmark = pytest.mark.feature("HC-SDK-079")


def setup():
    engine, store, clock = make_engine(grant())
    return engine, store, RevocationCoordinator(store, clock)


def test_revocation_denies_subsequent_decisions_and_cancels_work():
    engine, store, coord = setup()
    token = coord.register_operation("tenant-a", "subject-1", "synthetic")
    other = coord.register_operation("tenant-a", "subject-1", "file.gpx")
    seen = []
    coord.on_revoke(lambda t, s, src: seen.append(src))
    result = coord.revoke("tenant-a", "subject-1", "g1")
    assert result.cancelled_operations == 1 and token.cancelled and not other.cancelled
    with pytest.raises(OperationCancelledError):
        token.raise_if_cancelled()
    assert not engine.decide(ctx(), Operation.STORE, [DataCategory.ACTIVITY]).allowed
    assert seen == ["synthetic"]


def test_already_revoked_is_idempotent_and_unknown_grant_not_found():
    _, _, coord = setup()
    first = coord.revoke("tenant-a", "subject-1", "g1")
    second = coord.revoke("tenant-a", "subject-1", "g1")
    assert second.already_revoked and second.cleanup_tasks == () and len(first.cleanup_tasks) == 2
    with pytest.raises(NotFoundError):
        coord.revoke("tenant-a", "subject-1", "missing")
    with pytest.raises(NotFoundError):
        coord.revoke("tenant-b", "subject-1", "g1")


def test_cleanup_tracking_requires_evidence_and_failures_stay_outstanding():
    _, _, coord = setup()
    tasks = coord.revoke("tenant-a", "subject-1", "g1").cleanup_tasks
    with pytest.raises(ValueError):
        coord.complete_cleanup(tasks[0].task_id, evidence_ref="")
    coord.complete_cleanup(tasks[0].task_id, evidence_ref="consumer-receipt-1")
    failed = coord.fail_cleanup(tasks[1].task_id)
    assert failed.status is CleanupStatus.FAILED
    outstanding = coord.outstanding("tenant-a", "subject-1")
    assert [t.task_id for t in outstanding] == [tasks[1].task_id]


def test_race_between_revoke_and_processing():
    engine, store, coord = setup()
    token = coord.register_operation("tenant-a", "subject-1", "synthetic")
    decision = engine.decide(ctx(), Operation.STORE, [DataCategory.ACTIVITY])
    processed = []
    barrier = threading.Barrier(2)

    def worker():
        barrier.wait()
        for i in range(10_000):
            if token.cancelled:
                break
            processed.append(i)

    t = threading.Thread(target=worker)
    t.start()
    barrier.wait()
    coord.revoke("tenant-a", "subject-1", "g1")
    t.join()
    assert token.cancelled
    assert not engine.recheck(decision, ctx())  # checkpoint commit would be refused


def test_cancellation_token_semantics():
    t = CancellationToken()
    assert not t.cancelled and not t.wait(0)
    t.cancel("x" * 100)
    t.cancel("second")
    assert t.reason == "x" * 64


def test_failing_listener_does_not_skip_cleanup_and_retry_fills_tasks():
    _, _, coord = setup()

    def boom(*a):
        raise RuntimeError("listener down")

    coord.on_revoke(boom)
    result = coord.revoke("tenant-a", "subject-1", "g1")
    assert len(result.cleanup_tasks) == 2 and coord.listener_failures == 1
    assert coord.revoke("tenant-a", "subject-1", "g1").cleanup_tasks == ()


def test_registration_racing_revocation_returns_cancelled_token():
    engine, store, coord = setup()
    decision = engine.decide(ctx(), Operation.STORE, [DataCategory.ACTIVITY])
    coord.revoke("tenant-a", "subject-1", "g1")
    late = coord.register_operation("tenant-a", "subject-1", "synthetic", decision_issued_at=decision.issued_at)
    assert late.cancelled


def test_revoke_regrant_revoke_creates_new_cleanup():
    _, store, coord = setup()
    first = coord.revoke("tenant-a", "subject-1", "g1")
    store.put(grant(version=2))
    second = coord.revoke("tenant-a", "subject-1", "g1")
    assert len(first.cleanup_tasks) == 2 and len(second.cleanup_tasks) == 2
    assert {t.task_id for t in first.cleanup_tasks}.isdisjoint({t.task_id for t in second.cleanup_tasks})


def test_revocation_marker_is_monotonic_and_after_store_update():
    engine, store, coord = setup()
    d = engine.decide(ctx(), Operation.STORE, [DataCategory.ACTIVITY])
    coord.revoke("tenant-a", "subject-1", "g1")
    key = ("tenant-a", "subject-1", "synthetic")
    marker = coord._revoked_at[key]
    assert marker >= d.issued_at
    store.put(grant(version=2))
    coord.revoke("tenant-a", "subject-1", "g1")
    assert coord._revoked_at[key] >= marker
