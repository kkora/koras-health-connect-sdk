from datetime import UTC, datetime, timedelta

import pytest

from koras_health_connect.abstractions.adapter import ReadQuery
from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.core.cancellation import CancellationToken
from koras_health_connect.core.errors import ContractValidationError
from koras_health_connect.synchronization.schedule import BackfillPlanner, run_backfill
from tests.support.factories import ctx
from tests.unit.sync.helpers import engine

pytestmark = pytest.mark.feature("HC-SDK-059")
Q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=3)
NOW = datetime(2026, 6, 1, tzinfo=UTC)
START, END = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 29, tzinfo=UTC)


def test_windows_tracked_independently_and_replay_deduplicated():
    eng, sink, store, *_ = engine(days=20)
    plan = BackfillPlanner(window_days=7).plan(START, END, now=NOW, history_days=None)
    r = run_backfill(eng, ctx(), Q, plan)
    assert r.windows_planned == 4 and r.windows_completed == 4 and sink.count(ctx().scope) == 20
    again = run_backfill(eng, ctx(), Q, plan)
    assert sum(x.records_persisted for x in again.results) == 0


def test_history_rights_and_window_limits_enforced():
    p = BackfillPlanner(window_days=7, max_windows=3)
    windows = p.plan(datetime(2025, 1, 1, tzinfo=UTC), NOW, now=NOW, history_days=14)
    assert windows[0].start == NOW - timedelta(days=14) and len(windows) == 2
    with pytest.raises(ContractValidationError):
        p.plan(START, NOW, now=NOW, history_days=None)
    with pytest.raises(ContractValidationError):
        p.plan(END, START, now=NOW, history_days=None)


def test_quota_partial_pages_cancellation_and_revocation_stop():
    eng, sink, store, sdk, _ = engine(days=20)
    plan = BackfillPlanner(window_days=7).plan(START, END, now=NOW, history_days=None)
    assert run_backfill(eng, ctx(), Q, plan, max_requests=3).stopped_reason == "quota_exhausted"
    t = CancellationToken()
    t.cancel()
    assert run_backfill(eng, ctx(), Q, plan, cancel=t).stopped_reason == "cancelled"
    sdk.revocation.revoke("tenant-a", "subject-1", "g1")
    assert run_backfill(eng, ctx(), Q, plan).stopped_reason == "denied"


# --- W3/W4 independent review M5: provider history and request quota are enforced inside windows too ---
def test_request_quota_bounds_pages_within_a_window():
    eng, sink, store, *_ = engine(days=20)
    plan = BackfillPlanner(window_days=28).plan(START, END, now=NOW, history_days=None)  # one large window
    r = run_backfill(eng, ctx(), Q, plan, max_requests=2)
    assert r.stopped_reason == "quota_exhausted" and sum(x.pages for x in r.results) == 2
    assert r.results[0].status.value == "partial"


def test_windows_outside_declared_history_are_never_requested():
    from tests.unit.connections.cloud import API, cloud_env, item, page

    e = cloud_env()  # the synthetic cloud spec declares 90 days of history
    now = e["clock"].now()
    plan = BackfillPlanner(window_days=30).plan(now - timedelta(days=200), now, now=now, history_days=None)
    e["transport"].add("GET", f"{API}/v1/activities", page([item(1)]))
    q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=10)
    r = run_backfill(e["engine"], e["ctx"], q, plan)
    cutoff = now - timedelta(days=90)
    assert len(r.results) == sum(1 for w in plan if w.end > cutoff) < len(plan)
    assert len(e["transport"].requests) == len(r.results)


def test_windows_outside_history_are_reported_not_silently_dropped():
    from tests.unit.connections.cloud import API, cloud_env, item, page

    e = cloud_env()
    now = e["clock"].now()
    plan = BackfillPlanner(window_days=30).plan(now - timedelta(days=200), now, now=now, history_days=None)
    e["transport"].add("GET", f"{API}/v1/activities", page([item(1)]))
    r = run_backfill(e["engine"], e["ctx"], ReadQuery(categories=frozenset({DataCategory.ACTIVITY})), plan)
    assert r.windows_outside_history > 0
    assert r.windows_outside_history + len(r.results) == r.windows_planned
