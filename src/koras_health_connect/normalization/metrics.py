"""Domain metric rules and helpers (HC-SDK-026..050).

These functions interpret canonical records without computing coaching, predictions or derived
scores. Each returns value-free ``QualityIssue`` lists or plain projections of source-reported data.
``domain_issues`` is invoked by ``normalization.quality.validate_record``.
"""

from __future__ import annotations

from koras_health_connect.abstractions.contracts import ContractModel
from koras_health_connect.models import ActivityRecord, CanonicalRecord, MeasuredValue, SportType, WorkoutRecord
from koras_health_connect.models.base import QualityIssue, QualitySeverity
from koras_health_connect.models.values import Instant


def _issue(code: str, path: str, severity: QualitySeverity = QualitySeverity.WARNING) -> QualityIssue:
    return QualityIssue(code=code, path=path, severity=severity)


# --- HC-SDK-026 Running activities --------------------------------------------------------------
RUNNING_SUB_SPORTS = frozenset({"trail", "treadmill", "track", "street", "road"})
#: Above this sustained average speed a "run" is almost certainly mislabelled (data quality only).
RUN_MAX_AVG_SPEED = 12.0  # m/s


def running_issues(a: ActivityRecord) -> list[QualityIssue]:
    if a.sport is not SportType.RUNNING:
        return []
    out = []
    if a.avg_speed.is_present and a.avg_speed.value is not None and a.avg_speed.value > RUN_MAX_AVG_SPEED:
        out.append(_issue("RUN_SPEED_IMPLAUSIBLE", "avg_speed"))
    if a.sub_sport is not None and a.sub_sport not in RUNNING_SUB_SPORTS:
        out.append(_issue("RUN_SUB_SPORT_UNMAPPED", "sub_sport"))
    if a.sub_sport == "treadmill" and a.indoor is False:
        out.append(_issue("TREADMILL_MARKED_OUTDOOR", "indoor"))
    return out


# --- HC-SDK-032 Heart rate ------------------------------------------------------------------------
class HeartRatePoint(ContractModel):
    """Source-reported heart rate at a time; ``bpm`` is None when the sample has no reading."""

    time: Instant
    bpm: float | None


def heart_rate_series(workout: WorkoutRecord) -> list[HeartRatePoint]:
    """Samples in source order. Absent readings stay None (never zero); nothing is interpolated."""
    return [HeartRatePoint(time=s.time, bpm=s.heart_rate) for s in workout.samples]


def heart_rate_summary(activity: ActivityRecord) -> dict[str, MeasuredValue]:
    """Source-reported summary only. It is never recomputed from samples, even when samples exist."""
    return {"average": activity.avg_heart_rate, "maximum": activity.max_heart_rate}


def heart_rate_issues(record: CanonicalRecord) -> list[QualityIssue]:
    out: list[QualityIssue] = []
    if isinstance(record, WorkoutRecord) and record.samples:
        if all(s.heart_rate is None for s in record.samples) and any(
            lap.avg_heart_rate.is_present for lap in record.laps
        ):
            out.append(_issue("HR_SUMMARY_WITHOUT_SAMPLES", "samples"))
        if any(s.heart_rate == 0 for s in record.samples):
            out.append(_issue("HR_ZERO_READING", "samples", QualitySeverity.ERROR))
    return out


def domain_issues(record: CanonicalRecord) -> list[QualityIssue]:
    out: list[QualityIssue] = []
    if isinstance(record, ActivityRecord):
        out.extend(running_issues(record))
    out.extend(heart_rate_issues(record))
    return out
