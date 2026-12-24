import itertools
from datetime import UTC, datetime

import pytest

from koras_health_connect.file_import import import_file
from koras_health_connect.models import (
    ActivityRecord,
    CadenceSemantic,
    Sample,
    SportType,
    ValueStatus,
    WorkoutRecord,
    measure,
)
from koras_health_connect.normalization.quality import validate_record
from koras_health_connect.testing.fixtures import synthetic_workout_json
from tests.support.factories import ctx
from tests.support.records import envelope, instant

pytestmark = pytest.mark.feature("HC-SDK-048")


def fit(**kw):
    r = import_file(ctx(source="file.json"), data=synthetic_workout_json(datetime(2026, 3, 1, tzinfo=UTC), **kw))
    return [x for x in r.records if isinstance(x, (ActivityRecord, WorkoutRecord))]


def test_units_separated_and_sport_specific_cadence_labels():
    run_a, run_w = fit()
    bike_a, bike_w = fit(sport="cycling")
    assert run_a.cadence_semantic is CadenceSemantic.STRIDES_PER_MINUTE and run_a.avg_cadence.unit == "strides/min"
    assert bike_a.cadence_semantic is CadenceSemantic.RPM and bike_a.avg_cadence.unit == "rpm"
    assert bike_a.avg_power.unit == "W" and run_a.avg_speed.unit == "m/s"
    assert validate_record(run_a).status.value == "valid" and validate_record(bike_a).status.value == "valid"


def test_zero_vs_absent_power():
    run_a, run_w = fit()
    assert run_a.avg_power.status is ValueStatus.MISSING and run_w.samples[0].power is None
    zero = ActivityRecord(**envelope(sport=SportType.CYCLING, avg_power=measure(0, "W")))
    assert zero.avg_power.is_present and zero.avg_power.value == 0


def test_cadence_semantic_mismatches_flagged():
    bad_unit = ActivityRecord(
        **envelope(sport=SportType.RUNNING, cadence_semantic=CadenceSemantic.SPM, avg_cadence=measure(90, "rpm"))
    )
    bad_sport = ActivityRecord(**envelope("b", sport=SportType.CYCLING, cadence_semantic=CadenceSemantic.SPM))
    unknown = ActivityRecord(**envelope("c", avg_cadence=measure(80, "rpm")))
    assert "CADENCE_UNIT_MISMATCH" in {i.code for i in validate_record(bad_unit).issues}
    assert "CADENCE_SEMANTIC_SPORT_MISMATCH" in {i.code for i in validate_record(bad_sport).issues}
    assert "CADENCE_SEMANTIC_UNKNOWN" in {i.code for i in validate_record(unknown).issues}


def test_timestamp_alignment_of_samples():
    _, w = fit()
    times = [s.time.utc for s in w.samples]
    assert all((b - a).total_seconds() == 10 for a, b in itertools.pairwise(times))
    aid = ActivityRecord(**envelope("x")).record_id
    unordered = WorkoutRecord(
        **envelope("w"),
        activity_id=aid,
        samples=(Sample(time=instant(5), power=100.0), Sample(time=instant(1), power=90.0)),
    )
    assert "SAMPLES_UNORDERED" in {i.code for i in validate_record(unordered).issues}
