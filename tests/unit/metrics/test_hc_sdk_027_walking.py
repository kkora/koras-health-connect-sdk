import pytest

from koras_health_connect.file_import import import_file
from koras_health_connect.file_import.tabular import ColumnMapping, ColumnSpec
from koras_health_connect.models import ActivityRecord, SportType, ValueStatus, measure
from koras_health_connect.normalization.sports import map_sport
from koras_health_connect.testing.fixtures import synthetic_gpx
from tests.support.factories import ctx
from tests.support.records import envelope
from tests.unit.metrics.w3_helpers import codes

pytestmark = pytest.mark.feature("HC-SDK-027")


@pytest.mark.parametrize("label", ["walking", "Walk", "walk"])
def test_walking_never_misclassified_as_running(label):
    assert map_sport("csv", label)[0] is SportType.WALKING
    assert map_sport("csv", "hiking")[0] is SportType.HIKING


def test_walking_from_files_with_missing_duration_and_units():
    m = ColumnMapping(
        record_type="activity",
        start_column="s",
        fields={
            "sport": ColumnSpec(column="t"),
            "distance": ColumnSpec(column="mi", unit="mi"),
            "elapsed_time": ColumnSpec(column="min", unit="min"),
        },
    )
    (a,) = import_file(
        ctx(source="file.csv"), data=b"s,t,mi,min\n2026-03-01T07:00:00Z,walking,1.5,\n", mapping=m
    ).records
    assert (
        a.sport is SportType.WALKING
        and a.elapsed_time.status is ValueStatus.MISSING
        and round(a.distance.value) == 2414
    )
    g = next(
        r
        for r in import_file(ctx(source="file.gpx"), data=synthetic_gpx(sport="walk")).records
        if isinstance(r, ActivityRecord)
    )
    assert g.sport is SportType.WALKING


def test_unsupported_subtype_retained_and_speed_flagged():
    sport, _ = map_sport("csv", "nordic_walking")
    assert sport is SportType.OTHER
    fast = ActivityRecord(**envelope(sport=SportType.WALKING, avg_speed=measure(6, "m/s")))
    assert "WALK_SPEED_IMPLAUSIBLE" in codes(fast)
