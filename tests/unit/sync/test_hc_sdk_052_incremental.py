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
