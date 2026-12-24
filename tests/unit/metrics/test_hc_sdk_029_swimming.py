from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from koras_health_connect.file_import import import_file
from koras_health_connect.models import ActivityRecord, SportType, SwimEnvironment, SwimLength, WorkoutRecord, measure
from koras_health_connect.normalization.metrics import swim_distance_consistency
from koras_health_connect.testing.fixtures import synthetic_workout_json
from tests.support.factories import ctx
from tests.support.records import envelope, interval
from tests.unit.metrics.w3_helpers import codes

pytestmark = pytest.mark.feature("HC-SDK-029")


def pool(rid="p", **kw):
    return ActivityRecord(**envelope(rid, sport=SportType.SWIMMING, swim_environment=SwimEnvironment.POOL, **kw))


def test_pool_length_distinct_from_total_distance_in_yards_and_metres():
    a = pool(pool_length=measure(25, "yd"), distance=measure(1000, "yd"))
    assert round(a.pool_length.value, 2) == 22.86 and a.pool_length.original_unit == "yd"
    assert round(a.distance.value, 1) == 914.4


def test_open_water_without_route_and_pool_length_rejected_there():
    fit = import_file(
        ctx(source="file.json"),
        data=synthetic_workout_json(
            datetime(2026, 3, 1, tzinfo=UTC), sport="swimming", sub_sport="open_water", with_gps=False
        ),
    ).records
    a = next(x for x in fit if isinstance(x, ActivityRecord))
    assert a.swim_environment is SwimEnvironment.OPEN_WATER
    bad = ActivityRecord(
        **envelope(sport=SportType.SWIMMING, swim_environment=SwimEnvironment.OPEN_WATER, pool_length=measure(25, "m"))
    )
    assert "POOL_LENGTH_IN_OPEN_WATER" in codes(bad)
    with pytest.raises(ValidationError):
        ActivityRecord(**envelope(sport=SportType.RUNNING, pool_length=measure(25, "m")))


def test_laps_lengths_and_missing_fields():
    a = pool(distance=measure(100, "m"))
    lengths = tuple(
        SwimLength(index=i, interval=interval(i * 30, (i + 1) * 30), length=measure(25, "m"), strokes=18)
        for i in range(4)
    )
    w = WorkoutRecord(**envelope("w"), activity_id=a.record_id, swim_lengths=lengths)
    assert swim_distance_consistency(a, w) == []
    short = WorkoutRecord(**envelope("w2"), activity_id=a.record_id, swim_lengths=lengths[:2])
    assert [i.code for i in swim_distance_consistency(a, short)] == ["SWIM_DISTANCE_MISMATCH"]
    mixed = WorkoutRecord(
        **envelope("w3"),
        activity_id=a.record_id,
        swim_lengths=(lengths[0], SwimLength(index=1, interval=interval(30, 60), length=measure(25, "yd"))),
    )
    assert "SWIM_LENGTHS_INCONSISTENT" in codes(mixed)
    assert "SWIM_ENVIRONMENT_UNKNOWN" in codes(ActivityRecord(**envelope("u", sport=SportType.SWIMMING)))
