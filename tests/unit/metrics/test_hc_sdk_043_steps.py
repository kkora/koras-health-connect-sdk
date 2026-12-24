from datetime import date

import pytest

from koras_health_connect.models import (
    Aggregation,
    Instant,
    TimeInterval,
    WellnessMetric,
    WellnessObservation,
    ZoneStatus,
    measure,
)
from koras_health_connect.normalization.metrics import daily_totals
from tests.support.records import T0, envelope
from tests.unit.metrics.w3_helpers import codes, status

pytestmark = pytest.mark.feature("HC-SDK-043")


def day(steps, source="synthetic", rid="d", local=date(2026, 6, 1)):
    if local is None:
        start = Instant(utc=T0, zone_status=ZoneStatus.UTC_REPORTED, original_offset_minutes=0)
    else:
        start = Instant(utc=T0, zone_status=ZoneStatus.OFFSET_ONLY, original_offset_minutes=120, local_date=local)
    end = Instant(utc=T0.replace(day=2), zone_status=ZoneStatus.UTC_REPORTED, original_offset_minutes=0)
    return WellnessObservation(
        **envelope(rid, source=source, interval=TimeInterval(start=start, end=end)),
        metric=WellnessMetric.STEPS,
        kind="aggregate",
        aggregation=Aggregation.SUM,
        value=measure(steps, "count"),
    )


def test_daily_totals_keep_local_day_and_integer_counts():
    d = day(10234)
    assert status(d) == "valid" and d.interval.start.local_date == date(2026, 6, 1)
    assert "STEPS_NOT_NON_NEGATIVE_INTEGER" in codes(day(10.5, rid="x"))


def test_overlapping_source_totals_never_summed():
    totals, conflicts = daily_totals([day(10000), day(9500, source="file.csv", rid="c")])
    assert totals == {("synthetic", "2026-06-01"): 10000, ("file.csv", "2026-06-01"): 9500} and conflicts == []
    totals, conflicts = daily_totals([day(10000), day(200, rid="dup"), day(300, rid="dup2")])
    assert totals == {}  # none of several same-source totals is chosen
    assert [(c.source_id, c.reason) for c in conflicts] == [("synthetic", "multiple_totals")]


def test_missing_time_zone_flagged():
    unknown = day(5000, rid="u", local=None)
    assert "MISSING_LOCAL_DAY" in codes(unknown) and daily_totals([unknown]) == ({}, [])


def test_only_single_day_sum_windows_count_as_daily_totals():
    from datetime import timedelta

    def window(steps, hours, rid, aggregation=Aggregation.SUM):
        start = Instant(
            utc=T0, zone_status=ZoneStatus.OFFSET_ONLY, original_offset_minutes=120, local_date=date(2026, 6, 1)
        )
        end = Instant(utc=T0 + timedelta(hours=hours), zone_status=ZoneStatus.UTC_REPORTED, original_offset_minutes=0)
        return WellnessObservation(
            **envelope(rid, interval=TimeInterval(start=start, end=end)),
            metric=WellnessMetric.STEPS,
            kind="aggregate",
            aggregation=aggregation,
            value=measure(steps, "count"),
        )

    totals, conflicts = daily_totals(
        [
            window(70000, 24 * 7, "week"),
            window(900, 1, "hour"),
            window(800, 1, "hour2"),
            window(5, 24, "avg", Aggregation.AVERAGE),
        ]
    )
    assert totals == {}
    assert sorted(c.reason for c in conflicts) == ["not_a_daily_window"] * 3 + ["not_a_sum"]
    assert daily_totals([window(8000, 23, "dst")])[0] == {("synthetic", "2026-06-01"): 8000}  # DST day
