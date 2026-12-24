from datetime import UTC, datetime

import pytest

from koras_health_connect.file_import import import_file
from koras_health_connect.models import ActivityRecord, Lap, LapTrigger, ValueStatus, WorkoutRecord, measure
from koras_health_connect.normalization.metrics import lap_totals_consistency
from koras_health_connect.normalization.quality import validate_record
from koras_health_connect.testing.fit_writer import synthetic_run
from koras_health_connect.testing.fixtures import synthetic_tcx
from tests.support.factories import ctx
from tests.support.records import envelope, interval

pytestmark = pytest.mark.feature("HC-SDK-049")


def records(fmt, data):
    r = import_file(ctx(source=f"file.{fmt}"), data=data)
    return (
        next(x for x in r.records if isinstance(x, ActivityRecord)),
        next(x for x in r.records if isinstance(x, WorkoutRecord)),
    )


def test_lap_identity_order_and_triggers_deterministic():
    a, w = records("fit", synthetic_run(datetime(2026, 3, 1, tzinfo=UTC), laps=3))
    assert [lap.index for lap in w.laps] == [0, 1, 2]
    assert [lap.trigger for lap in w.laps] == [LapTrigger.DISTANCE, LapTrigger.DISTANCE, LapTrigger.SESSION_END]
    a2, w2 = records("fit", synthetic_run(datetime(2026, 3, 1, tzinfo=UTC), laps=3))
    assert w2.laps == w.laps
    assert lap_totals_consistency(w, a) == []


def test_manual_and_automatic_laps_from_tcx():
    _, w = records("tcx", synthetic_tcx(laps=2))
    assert [lap.trigger for lap in w.laps] == [LapTrigger.DISTANCE, LapTrigger.MANUAL]


def test_overlapping_and_out_of_range_laps_flagged_not_corrected():
    aid = ActivityRecord(**envelope("a")).record_id
    w = WorkoutRecord(
        **envelope("w", interval=interval(0, 1000)),
        activity_id=aid,
        laps=(Lap(index=0, interval=interval(0, 600)), Lap(index=1, interval=interval(500, 1200))),
    )
    codes = {i.code for i in validate_record(w).issues}
    assert {"LAP_OVERLAP", "LAP_OUTSIDE_WORKOUT"} <= codes
    assert w.laps[1].interval.start.utc < w.laps[0].interval.end.utc  # unchanged


def test_missing_lap_totals_stay_missing_and_mismatch_reported():
    aid = ActivityRecord(**envelope("a")).record_id
    w = WorkoutRecord(**envelope("w"), activity_id=aid, laps=(Lap(index=0, interval=interval(0, 60)),))
    assert w.laps[0].distance.status is ValueStatus.MISSING
    act = ActivityRecord(**envelope("b", distance=measure(5000, "m")))
    w2 = WorkoutRecord(
        **envelope("w2"),
        activity_id=act.record_id,
        laps=(Lap(index=0, interval=interval(0, 60), distance=measure(1000, "m")),),
    )
    assert [i.code for i in lap_totals_consistency(w2, act)] == ["LAP_DISTANCE_MISMATCH"]
    assert lap_totals_consistency(w, act) == []
