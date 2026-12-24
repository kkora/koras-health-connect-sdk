import pytest

from koras_health_connect.abstractions.adapter import ReadQuery
from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.core.errors import CursorExpiredError
from tests.unit.connections.cloud import API, cloud_env, item, page

pytestmark = pytest.mark.feature("HC-SDK-052")
Q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=10)
URL = f"{API}/v1/activities"


def test_continuation_then_watermark_based_increment():
    e = cloud_env()
    e["transport"].add("GET", URL, page([item(1), item(2)], nxt="p2"), page([item(3)]))
    first = e["engine"].run(e["ctx"], Q, mode="incremental")
    assert first.status.value == "completed" and first.records_persisted == 3
    e["transport"].add("GET", URL, page([item(3), item(4)]))  # overlapping window replays item 3
    second = e["engine"].run(e["ctx"], Q, mode="incremental")
    assert second.records_persisted == 1 and second.duplicates_skipped == 1
    assert "start" in e["transport"].requests[-1].masked_form  # resumed from the watermark


def test_failed_acknowledgment_is_replay_safe():
    e = cloud_env()
    e["engine"].sink.fail_next = 1
    e["transport"].add("GET", URL, page([item(1)]))
    assert e["engine"].run(e["ctx"], Q, mode="incremental").status.value == "failed"
    assert e["engine"].run(e["ctx"], Q, mode="incremental").records_persisted == 1


def test_out_of_order_events_and_rate_limit():
    e = cloud_env()
    e["transport"].add(
        "GET", URL, page([], status=429, headers={"Retry-After": "1"}), page([item(5, day=2), item(1, day=0)])
    )
    r = e["engine"].run(e["ctx"], Q, mode="incremental")
    assert r.status.value == "completed" and r.records_persisted == 2 and r.retries == 1


def test_stale_cursor_requires_explicit_reset_plan():
    e = cloud_env()
    e["transport"].add("GET", URL, page([item(1)]))
    e["engine"].run(e["ctx"], Q, mode="incremental")

    def expired(_form):
        raise CursorExpiredError()

    e["transport"].add("GET", URL, expired)
    r = e["engine"].run(e["ctx"], Q, mode="incremental")
    assert r.status.value == "failed" and r.error_code == "HC-VAL-006"
    again = e["engine"].run(e["ctx"], Q, mode="incremental")
    assert again.error_code == "HC-VAL-006"  # blocked until an explicit reset
    plan = e["engine"].reset_plan(e["ctx"], Q)
    assert plan.required and plan.resume_from is not None
    e["engine"].reset(e["ctx"], Q)
    e["transport"]._routes.clear()
    e["transport"].add("GET", URL, page([item(1), item(2)]))
    assert e["engine"].run(e["ctx"], Q, mode="incremental").status.value == "completed"


# --- W3/W4 independent review H1: the watermark must never skip unread or late-arriving records ---
def _recording(responses, starts):
    queue = list(responses)

    def handler(form):
        starts.append(form.get("start"))
        return queue.pop(0) if len(queue) > 1 else queue[0]

    return handler


def test_late_arriving_record_within_lookback_is_fetched():
    e = cloud_env()
    e["transport"].add("GET", URL, page([item(1, day=5)]))
    assert e["engine"].run(e["ctx"], Q, mode="incremental").records_persisted == 1
    starts = []
    late = item(2, day=3)  # older than the watermark, synced to the provider later
    e["transport"].add("GET", URL, _recording([page([late, item(1, day=5)])], starts))
    r = e["engine"].run(e["ctx"], Q, mode="incremental")
    assert r.records_persisted == 1 and r.duplicates_skipped == 1
    assert starts[0] < late["start"]  # the request window reaches below the late record


def test_interrupted_newest_first_run_then_reset_rereads_older_records():
    e = cloud_env()

    def expired(_form):
        raise CursorExpiredError()

    newest, older = item(9, day=20), item(1, day=2)
    e["transport"].add("GET", URL, page([newest], nxt="p2"), expired)
    first = e["engine"].run(e["ctx"], Q, mode="incremental")
    assert first.status.value == "failed" and first.records_persisted == 1
    plan = e["engine"].reset_plan(e["ctx"], Q)
    assert plan.required and plan.discards_pending_progress and plan.resume_from is None
    e["engine"].reset(e["ctx"], Q)
    e["transport"]._routes.clear()
    starts = []
    e["transport"].add("GET", URL, _recording([page([newest, older])], starts))
    again = e["engine"].run(e["ctx"], Q, mode="incremental")
    assert again.status.value == "completed" and again.records_persisted == 1  # the older record is not lost
    assert starts == ["2026-03-03T12:00:00Z"]  # no completed window: the whole history window (90 days) is re-read


def test_reset_is_authorized_and_audited():
    from koras_health_connect.core.errors import PolicyDeniedError
    from koras_health_connect.privacy.audit import AuditAction

    e = cloud_env()

    def expired(_form):
        raise CursorExpiredError()

    e["transport"].add("GET", URL, expired)
    e["engine"].run(e["ctx"], Q, mode="incremental")
    e["sdk"].revocation.revoke("tenant-a", "subject-1", "g-cloud")
    with pytest.raises(PolicyDeniedError):
        e["engine"].reset(e["ctx"], Q)
    with pytest.raises(PolicyDeniedError):
        e["engine"].reset_plan(e["ctx"], Q)
    f = cloud_env()
    f["transport"].add("GET", URL, expired)
    f["engine"].run(f["ctx"], Q, mode="incremental")
    f["engine"].reset(f["ctx"], Q)
    assert AuditAction.CHECKPOINT_RESET in [ev.action for ev in f["audit"].events]


def test_negative_lookback_rejected():
    from datetime import timedelta

    from koras_health_connect.synchronization.checkpoint import InMemoryCheckpointStore, InMemoryRecordSink
    from koras_health_connect.synchronization.engine import SyncEngine

    e = cloud_env()
    with pytest.raises(ValueError):
        SyncEngine(e["sdk"], InMemoryRecordSink(), InMemoryCheckpointStore(), incremental_lookback=timedelta(-1))


def test_unavailable_audit_sink_blocks_the_reset():
    from koras_health_connect.core.errors import PolicyDeniedError

    e = cloud_env()

    def expired(_form):
        raise CursorExpiredError()

    e["transport"].add("GET", URL, expired)
    e["engine"].run(e["ctx"], Q, mode="incremental")
    plan = e["engine"].reset_plan(e["ctx"], Q)

    def broken(_event):
        raise RuntimeError("sink down")

    e["audit"].append = broken
    with pytest.raises(PolicyDeniedError, match="HC-POL-005"):
        e["engine"].reset(e["ctx"], Q)
    assert plan.required and e["engine"].checkpoints.get(next(iter_keys(e))).status.value == "reset_required"


def iter_keys(e):
    from koras_health_connect.synchronization.checkpoint import CheckpointKey

    yield CheckpointKey.for_query(e["ctx"], Q)
