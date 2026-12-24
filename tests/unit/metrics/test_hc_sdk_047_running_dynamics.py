from datetime import UTC, datetime

import pytest

from koras_health_connect.file_import import import_file
from koras_health_connect.models import ActivityRecord, Sample, WorkoutRecord
from koras_health_connect.testing.fixtures import synthetic_workout_json
from tests.support.factories import ctx
from tests.support.records import envelope, instant
from tests.unit.metrics.w3_helpers import codes


def workout(**kw):
    data = synthetic_workout_json(datetime(2026, 3, 1, tzinfo=UTC), **kw)
    return next(r for r in import_file(ctx(source="file.json"), data=data).records if isinstance(r, WorkoutRecord))


pytestmark = pytest.mark.feature("HC-SDK-047")


def test_dynamics_samples_with_documented_units_from_import():
    s = workout().samples[0]
    assert s.vertical_oscillation_mm == 85.0 and s.ground_contact_time_ms == 240.0 and s.cadence == 85


def test_missing_dynamics_not_fabricated_and_types_distinct():
    assert all(
        s.vertical_oscillation_mm is None and s.ground_contact_time_ms is None for s in workout(sport="cycling").samples
    )
    assert {"vertical_oscillation_mm", "ground_contact_time_ms", "stride_length_m"} <= set(Sample.model_fields)


def test_out_of_range_dynamics_flagged():
    aid = ActivityRecord(**envelope("a")).record_id
    w = WorkoutRecord(
        **envelope("w"), activity_id=aid, samples=(Sample(time=instant(), ground_contact_time_ms=5000.0),)
    )
    assert "RUNNING_DYNAMICS_OUT_OF_RANGE" in codes(w)
