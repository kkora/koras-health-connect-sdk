import threading

import pytest

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose
from koras_health_connect.core.cancellation import CancellationToken
from koras_health_connect.core.errors import AuthorizationError
from koras_health_connect.providers.synthetic import FaultPlan
from tests.support.factories import ctx
from tests.unit.sync.helpers import ACT, engine

pytestmark = pytest.mark.feature("HC-SDK-055")


def test_manual_run_persists_and_advances_checkpoint_after_ack():
    eng, sink, store, sdk, adapter = engine(days=10)
    r = eng.run(ctx(), ACT)
    assert r.status.value == "completed" and r.records_persisted == 10 and r.pages == 3
    assert r.checkpoint_status.value == "complete" and r.checkpoint_version == 3 and sink.count(ctx().scope) == 10


def test_no_automatic_activity_and_invalid_context_denied():
    eng, sink, *_ = engine()
    assert sink.calls == 0
    with pytest.raises(AuthorizationError):
        eng.run(ctx(purpose=Purpose.DISPLAY, destination=Destination.USER_DISPLAY), ACT)
    denied = eng.run(ctx(source="synthetic", tenant="tenant-z"), ACT)
    assert denied.status.value == "denied" and denied.error_code == "HC-POL-003" and sink.calls == 0


def test_persistence_failure_does_not_advance_and_replay_recovers():
    eng, sink, store, *_ = engine(days=10)
    sink.fail_next = 1
    r1 = eng.run(ctx(), ACT)
    assert r1.status.value == "failed" and r1.checkpoint_version is None
    r2 = eng.run(ctx(), ACT)
    assert r2.status.value == "completed" and sink.count(ctx().scope) == 10


def test_failure_mid_run_is_partial_and_resumes_from_checkpoint():
    eng, sink, store, sdk, adapter = engine(days=10)
    calls = {"n": 0}
    real = sink.persist

    def flaky(batch):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("disk")
        return real(batch)

    sink.persist = flaky
    r1 = eng.run(ctx(), ACT)
    assert r1.status.value == "partial" and r1.records_persisted == 4 and r1.checkpoint_version == 1
    r2 = eng.run(ctx(), ACT)
    assert r2.status.value == "completed" and r2.pages == 2 and sink.count(ctx().scope) == 10


@pytest.mark.parametrize("mode", ["drop_one", "wrong_batch", "failure"])
def test_bad_ack_never_advances_checkpoint(mode):
    eng, sink, store, *_ = engine(days=4)
    sink.ack_mode = mode
    r = eng.run(ctx(), ACT)
    assert r.status.value == "failed" and r.error_code == "HC-INT-002" and r.checkpoint_version is None


def test_user_cancellation_and_redacted_result():
    eng, sink, *_ = engine()
    t = CancellationToken()
    t.cancel("user")
    r = eng.run(ctx(), ACT, cancel=t)
    assert r.status.value == "cancelled" and sink.calls == 0
    blob = r.model_dump_json()
    assert "tenant-a" not in blob and "bpm" not in blob


def test_revocation_mid_run_stops_before_commit():
    eng, sink, store, sdk, adapter = engine(days=10)
    real = sink.persist

    def revoke_then_persist(batch):
        ack = real(batch)
        sdk.revocation.revoke("tenant-a", "subject-1", "g1")
        return ack

    sink.persist = revoke_then_persist
    r = eng.run(ctx(), ACT)
    assert r.status.value == "cancelled" and r.checkpoint_version is None
    persisted = sink.records(ctx().scope)
    # dedup state committed after the revocation listener ran is purged when the run ends
    assert persisted and all(eng.dedup.lookup(ctx(), rec) is None for rec in persisted)
    assert eng.candidates(ctx()) == [] and eng.conflicts.list(ctx()) == []


def test_concurrent_runs_same_scope_do_not_double_commit():
    eng, sink, store, *_ = engine(days=12)
    results = []
    ths = [threading.Thread(target=lambda: results.append(eng.run(ctx(), ACT))) for _ in range(4)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    assert sink.count(ctx().scope) == 12
    assert any(r.status.value == "completed" for r in results)
    assert all(r.status.value in ("completed", "failed", "partial") for r in results)


def test_malformed_records_rejected_not_persisted():
    eng, sink, *_ = engine(days=4, faults=FaultPlan(malformed_on_pages=frozenset({0})))
    r = eng.run(ctx(), ACT)
    assert r.records_rejected == 1 and sink.count(ctx().scope) == 3


def test_category_denial_by_consent():
    from tests.support.factories import synthetic_sdk  # noqa: F401

    eng, *_ = engine(days=2, categories=[DataCategory.SLEEP])
    assert eng.run(ctx(), ACT).status.value == "denied"


def test_revocation_before_write_prevents_persistence():
    eng, sink, store, sdk, adapter = engine(days=10)
    real_read = sdk.read_page

    def read_then_revoke(*a, **k):
        page = real_read(*a, **k)
        sdk.revocation.revoke("tenant-a", "subject-1", "g1")
        return page

    sdk.read_page = read_then_revoke
    r = eng.run(ctx(), ACT)
    assert r.status.value == "cancelled" and sink.calls == 0 and r.records_persisted == 0


def test_candidates_scoped_and_state_purged_on_revocation():
    eng, sink, store, sdk, adapter = engine(days=3)
    eng.run(ctx(), ACT)
    assert eng.dedup.lookup(ctx(), sink.records(ctx().scope)[0]) is not None
    assert eng.candidates(ctx(tenant="tenant-b")) == []
    sdk.revocation.revoke("tenant-a", "subject-1", "g1")
    assert eng.dedup.lookup(ctx(), sink.records(ctx().scope)[0]) is None and eng.candidates(ctx()) == []
