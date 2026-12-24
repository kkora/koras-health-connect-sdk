from datetime import UTC, datetime

import pytest

from koras_health_connect.file_import import import_file
from koras_health_connect.models import ActivityRecord, Sample, ValueStatus, WorkoutRecord, measure
from koras_health_connect.normalization.metrics import heart_rate_series, heart_rate_summary
from koras_health_connect.normalization.quality import validate_record
from koras_health_connect.testing.fixtures import synthetic_workout_json
from tests.support.factories import ctx
from tests.support.records import envelope, instant

pytestmark = pytest.mark.feature("HC-SDK-032")


def imported(**kw):
    r = import_file(ctx(source="file.json"), data=synthetic_workout_json(datetime(2026, 3, 1, tzinfo=UTC), **kw))
    return (
        next(x for x in r.records if isinstance(x, ActivityRecord)),
        next(x for x in r.records if isinstance(x, WorkoutRecord)),
    )


def test_samples_in_bpm_with_time_and_provenance():
    a, w = imported()
    series = heart_rate_series(w)
    assert len(series) == 61 and series[0].bpm == 140 and series[0].time.utc == datetime(2026, 3, 1, tzinfo=UTC)
    assert a.avg_heart_rate.unit == "bpm" and w.provenance.file_fingerprint


def test_missing_vs_zero_and_summary_not_recomputed():
    a, w = imported(with_hr=False)
    assert all(p.bpm is None for p in heart_rate_series(w))
    assert heart_rate_summary(a)["average"].status is ValueStatus.MISSING
    act = ActivityRecord(**envelope(avg_heart_rate=measure(150, "bpm")))
    # summary is the source value, not an average of any samples
    assert heart_rate_summary(act)["average"].value == 150


def test_invalid_bpm_flagged():
    aid = ActivityRecord(**envelope("a")).record_id
    w = WorkoutRecord(
        **envelope("w"),
        activity_id=aid,
        samples=(Sample(time=instant(0), heart_rate=0.0), Sample(time=instant(1), heart_rate=400.0)),
    )
    codes = {i.code for i in validate_record(w).issues}
    assert {"HR_ZERO_READING", "OUT_OF_RANGE"} <= codes and validate_record(w).status.value == "invalid"


def test_missing_timestamp_cannot_form_a_sample():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Sample(heart_rate=120.0)  # type: ignore[call-arg]
