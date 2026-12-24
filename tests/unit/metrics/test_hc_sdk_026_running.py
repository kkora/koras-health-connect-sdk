from datetime import UTC, datetime

import pytest

from koras_health_connect.file_import import import_file
from koras_health_connect.file_import.tabular import ColumnMapping, ColumnSpec
from koras_health_connect.models import ActivityRecord, SportType, ValueStatus, measure
from koras_health_connect.normalization.quality import validate_record
from koras_health_connect.normalization.sports import map_sport
from koras_health_connect.testing.fixtures import synthetic_gpx, synthetic_tcx, synthetic_workout_json
from tests.support.factories import ctx
from tests.support.records import envelope

pytestmark = pytest.mark.feature("HC-SDK-026")


def first_activity(result):
    return next(r for r in result.records if isinstance(r, ActivityRecord))


def test_running_maps_consistently_across_formats_with_provenance():
    fit = first_activity(
        import_file(ctx(source="file.json"), data=synthetic_workout_json(datetime(2026, 3, 1, tzinfo=UTC)))
    )
    gpx = first_activity(import_file(ctx(source="file.gpx"), data=synthetic_gpx()))
    tcx = first_activity(import_file(ctx(source="file.tcx"), data=synthetic_tcx()))
    for a, src in ((fit, "file.json"), (gpx, "file.gpx"), (tcx, "file.tcx")):
        assert a.sport is SportType.RUNNING and a.provenance.source_id == src and a.provenance.source_record_id


def test_pause_elapsed_vs_moving_preserved():
    fit = first_activity(
        import_file(ctx(source="file.json"), data=synthetic_workout_json(datetime(2026, 3, 1, tzinfo=UTC)))
    )
    assert fit.elapsed_time.value == 600 and fit.moving_time.value == 580


def test_missing_distance_stays_unknown_and_mixed_units_normalize():
    m = ColumnMapping(
        record_type="activity",
        start_column="start",
        fields={
            "sport": ColumnSpec(column="sport"),
            "distance": ColumnSpec(column="d", unit="mi"),
            "elapsed_time": ColumnSpec(column="t", unit="min"),
        },
    )
    rows = "start,sport,d,t\n2026-03-01T07:00:00Z,running,,30\n2026-03-02T07:00:00Z,running,3,25\n"
    a, b = import_file(ctx(source="file.csv"), data=rows.encode(), mapping=m).records
    assert a.distance.status is ValueStatus.MISSING and a.elapsed_time.value == 1800
    assert round(b.distance.value) == 4828 and b.distance.original_unit == "mi"


@pytest.mark.parametrize(
    ("label", "sub", "expected"),
    [
        ("trail_running", None, ("running", "trail")),
        ("treadmill", None, ("running", "treadmill")),
        ("Running", "track", ("running", "track")),
        ("jogging", None, ("other", None)),
    ],
)
def test_running_vocabulary(label, sub, expected):
    sport, s = map_sport("csv", label, sub)
    assert (sport.value, s) == expected


def test_running_quality_rules_without_coaching():
    fast = ActivityRecord(**envelope(sport=SportType.RUNNING, avg_speed=measure(20, "m/s")))
    codes = {i.code for i in validate_record(fast).issues}
    assert "RUN_SPEED_IMPLAUSIBLE" in codes
    assert not any(n in ActivityRecord.model_fields for n in ("vo2_estimate", "race_prediction", "training_effect"))
