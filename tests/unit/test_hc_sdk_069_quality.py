from datetime import timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from koras_health_connect.core.errors import ContractValidationError
from koras_health_connect.models.activity import ActivityRecord
from koras_health_connect.models.base import QualityStatus
from koras_health_connect.models.body import BodyMeasurement, BodyMetric
from koras_health_connect.models.sleep import SleepSession, SleepStage, SleepStageType
from koras_health_connect.models.values import TimeInterval, measure
from koras_health_connect.models.wellness import ObservationKind, WellnessMetric, WellnessObservation
from koras_health_connect.models.workout import Lap, Sample, WorkoutRecord
from koras_health_connect.normalization.quality import (
    apply_quality,
    ensure_trusted,
    summarize,
    validate_payload,
    validate_record,
)
from koras_health_connect.normalization.timezones import from_naive_unknown
from tests.support.records import T0, envelope, instant, interval

pytestmark = pytest.mark.feature("HC-SDK-069")


def codes(report):
    return {i.code for i in report.issues}


def test_valid_record_and_unchecked_record_not_trusted():
    a = ActivityRecord(**envelope(avg_heart_rate=measure(140, "bpm"), max_heart_rate=measure(170, "bpm")))
    with pytest.raises(ContractValidationError):
        ensure_trusted(a)
    checked = apply_quality(a, now=T0)
    assert checked.quality.status is QualityStatus.VALID
    ensure_trusted(checked)


def test_out_of_range_invalidates_without_exposing_value():
    a = apply_quality(ActivityRecord(**envelope(avg_heart_rate=measure(999.123, "bpm"))))
    assert a.quality.status is QualityStatus.INVALID and "OUT_OF_RANGE" in codes(a.quality)
    with pytest.raises(ContractValidationError) as ei:
        ensure_trusted(a)
    exposed = {k: v for k, v in ei.value.to_dict().items() if k != "correlation_id"}  # random hex may contain "999"
    assert "999" not in str(exposed) and "999" not in a.quality.model_dump_json()


def test_warnings_are_deterministic():
    a = ActivityRecord(
        **envelope(
            elapsed_time=measure(100, "s"),
            moving_time=measure(500, "s"),
            active_energy=measure(900, "kcal"),
            total_energy=measure(500, "kcal"),
        )
    )
    r1, r2 = validate_record(a), validate_record(a)
    assert r1 == r2 and r1.status is QualityStatus.WARNING
    assert {"MOVING_EXCEEDS_ELAPSED", "ACTIVE_EXCEEDS_TOTAL_ENERGY"} <= codes(r1)


def test_future_and_unknown_zone_flags():
    a = ActivityRecord(**envelope())
    assert "FUTURE_TIMESTAMP" in codes(validate_record(a, now=T0 - timedelta(days=5)))
    unk = from_naive_unknown(T0.replace(tzinfo=None))
    b = ActivityRecord(**envelope(interval=TimeInterval(start=unk)))
    assert "ZONE_UNKNOWN" in codes(validate_record(b))


def test_workout_hierarchy_checks():
    act = ActivityRecord(**envelope("a"))
    w = WorkoutRecord(
        **envelope("w"),
        activity_id=act.record_id,
        laps=(Lap(index=0, interval=interval(0, 700)), Lap(index=1, interval=interval(600, 1200))),
        samples=(Sample(time=instant(10)), Sample(time=instant(5)), Sample(time=instant(99999))),
    )
    assert {"LAP_OVERLAP", "SAMPLES_UNORDERED", "SAMPLE_OUTSIDE_INTERVAL"} <= codes(validate_record(w))


def test_wellness_and_body_and_sleep_checks():
    steps = WellnessObservation(
        **envelope(), metric=WellnessMetric.STEPS, kind=ObservationKind.AGGREGATE, value=measure(10.5, "count")
    )
    hrv = WellnessObservation(
        **envelope("h"), metric=WellnessMetric.HRV, kind=ObservationKind.AGGREGATE, value=measure(50, "hrv_ms")
    )
    assert "STEPS_NOT_NON_NEGATIVE_INTEGER" in codes(validate_record(steps))
    assert "METHOD_UNKNOWN" in codes(validate_record(hrv))
    fat = BodyMeasurement(**envelope("b"), metric=BodyMetric.BODY_FAT_PERCENT, value=measure(150, "%"))
    assert validate_record(fat).status is QualityStatus.INVALID
    sleep = SleepSession(
        **envelope("s", interval=interval(0, 10000)),
        stages=(
            SleepStage(stage=SleepStageType.LIGHT, interval=interval(0, 3000)),
            SleepStage(stage=SleepStageType.DEEP, interval=interval(2000, 4000)),
            SleepStage(stage=SleepStageType.REM, interval=interval(5000, 6000)),
        ),
    )
    assert {"STAGE_OVERLAP", "STAGE_GAP"} <= codes(validate_record(sleep))


def test_payload_validation_reports_paths_not_values():
    data = envelope()
    data["scope"] = data["scope"].to_json_dict()
    data["provenance"] = data["provenance"].to_json_dict()
    data["interval"] = data["interval"].to_json_dict()
    data["avg_heart_rate"] = {"status": "present", "value": "SECRET-VALUE", "unit": "bpm"}
    rec, issues = validate_payload(ActivityRecord, data)
    assert rec is None and issues
    assert "SECRET-VALUE" not in str([i.to_json_dict() for i in issues])
    good = envelope()
    rec, issues = validate_payload(ActivityRecord, good)
    assert rec is not None and issues == ()


def test_summarize_counts():
    a = apply_quality(ActivityRecord(**envelope()))
    assert summarize([a.quality, a.quality])["valid"] == 2


@given(st.floats(allow_nan=False, allow_infinity=False, min_value=-1e6, max_value=1e6))
def test_property_heart_rate_boundaries(hr):
    a = ActivityRecord(**envelope(avg_heart_rate=measure(hr, "bpm")))
    report = validate_record(a)
    assert (report.status is QualityStatus.INVALID) == (not 20.0 <= hr <= 260.0)


def test_error_beyond_storage_cap_still_invalidates():
    act = ActivityRecord(**envelope("a"))
    samples = tuple(Sample(time=instant(i), heart_rate=100.0) for i in range(400))
    samples = (*samples[:-1], Sample(time=instant(399), heart_rate=999.0))
    lots_of_warnings = tuple(reversed(samples))  # unordered → warnings first
    w = WorkoutRecord(**envelope("w", interval=interval(0, 10)), activity_id=act.record_id, samples=lots_of_warnings)
    report = validate_record(w)
    assert report.status is QualityStatus.INVALID
    assert any(i.severity.value == "error" for i in report.issues)


def test_caller_supplied_quality_is_never_trusted():
    from koras_health_connect.models.base import QualityReport

    forged = ActivityRecord(
        **envelope(avg_heart_rate=measure(999, "bpm"), quality=QualityReport(status=QualityStatus.VALID))
    )
    with pytest.raises(ContractValidationError):
        ensure_trusted(forged)
    data = forged.to_json_dict()
    rec, _ = validate_payload(ActivityRecord, data)
    assert rec is not None and rec.quality.status is QualityStatus.INVALID


def test_future_check_runs_without_explicit_now_and_instant_range_bounded():
    from datetime import UTC, datetime

    from pydantic import ValidationError

    from koras_health_connect.models.values import Instant, ZoneStatus

    future = Instant(utc=datetime(2199, 1, 1, tzinfo=UTC), zone_status=ZoneStatus.UTC_REPORTED)
    a = ActivityRecord(**envelope(interval=TimeInterval(start=future)))
    assert "FUTURE_TIMESTAMP" in codes(validate_record(a))
    with pytest.raises(ValidationError):
        Instant(utc=datetime(9999, 12, 31, tzinfo=UTC), zone_status=ZoneStatus.UTC_REPORTED)


def test_many_errors_bounded_time():
    import time

    act = ActivityRecord(**envelope("a"))
    w = WorkoutRecord(
        **envelope("w", interval=interval(0, 100000)),
        activity_id=act.record_id,
        samples=tuple(Sample(time=instant(i), heart_rate=999.0, power=-5.0) for i in range(20000)),
    )
    start = time.perf_counter()
    report = validate_record(w)
    assert time.perf_counter() - start < 2.0
    assert report.status is QualityStatus.INVALID and len(report.issues) <= 256


def test_truncation_marker_present_when_cap_exceeded():
    act = ActivityRecord(**envelope("a"))
    w = WorkoutRecord(
        **envelope("w", interval=interval(0, 100000)),
        activity_id=act.record_id,
        samples=tuple(Sample(time=instant(i), heart_rate=999.0) for i in range(600)),
    )
    report = validate_record(w)
    assert "ISSUES_TRUNCATED" in codes(report) and len(report.issues) <= 256
