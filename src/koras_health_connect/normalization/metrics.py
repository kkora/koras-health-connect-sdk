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


# --- HC-SDK-042 Calories and energy expenditure ---------------------------------------------------
class EnergyBreakdown(ContractModel):
    """Active and total energy kept separate; canonical kcal with original unit retained."""

    active: MeasuredValue
    total: MeasuredValue
    basis: str  # "session" | "daily"


def energy_breakdown(record: CanonicalRecord) -> EnergyBreakdown | None:
    if isinstance(record, ActivityRecord):
        return EnergyBreakdown(active=record.active_energy, total=record.total_energy, basis="session")
    return None


ENERGY_METRICS = {"active_energy": "active", "total_energy": "total", "basal_energy": "basal"}


def energy_issues(record: CanonicalRecord) -> list[QualityIssue]:
    from koras_health_connect.models import WellnessObservation

    out: list[QualityIssue] = []
    if isinstance(record, WellnessObservation) and record.metric.value in ENERGY_METRICS:
        if record.value.is_present and record.value.unit != "kcal":
            out.append(_issue("ENERGY_UNIT_NOT_CANONICAL", "value", QualitySeverity.ERROR))
        if record.kind.value == "sample":
            out.append(_issue("ENERGY_SHOULD_BE_AGGREGATE", "kind"))
    return out


# --- HC-SDK-045 GPS and elevation -----------------------------------------------------------------
class RouteSummary(ContractModel):
    """Value-free route description safe for logs (no coordinates)."""

    points: int
    timed_points: int
    with_altitude: int
    with_accuracy: int


def route_summary(workout: WorkoutRecord) -> RouteSummary:
    r = workout.route
    return RouteSummary(
        points=len(r),
        timed_points=sum(1 for p in r if p.time is not None),
        with_altitude=sum(1 for p in r if p.altitude is not None),
        with_accuracy=sum(1 for p in r if p.horizontal_accuracy is not None),
    )


#: Largest plausible jump between consecutive timed points (data-quality guard, ~1000 km/h).
MAX_POINT_SPEED = 280.0  # m/s


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    import math

    r = 6_371_008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def gps_issues(record: CanonicalRecord) -> list[QualityIssue]:
    if not isinstance(record, WorkoutRecord) or len(record.route) < 2:
        return []
    out: list[QualityIssue] = []
    prev = None
    for i, pt in enumerate(record.route):
        if prev is not None and prev.time is not None and pt.time is not None:
            dt = (pt.time.utc - prev.time.utc).total_seconds()
            if dt < 0:
                out.append(_issue("ROUTE_TIME_REVERSED", f"route[{i}]"))
                break
            if dt > 0 and _haversine(prev.latitude, prev.longitude, pt.latitude, pt.longitude) / dt > MAX_POINT_SPEED:
                out.append(_issue("ROUTE_POINT_JUMP", f"route[{i}]"))
                break
        prev = pt
    return out


# --- HC-SDK-048 Power, cadence and speed ----------------------------------------------------------
#: Canonical unit each cadence semantic must use.
CADENCE_UNITS = {"rpm": "rpm", "spm": "spm", "strides_per_minute": "strides/min", "strokes_per_minute": "rpm"}
_SPORT_CADENCE = {
    SportType.CYCLING: {"rpm"},
    SportType.RUNNING: {"spm", "strides_per_minute"},
    SportType.WALKING: {"spm", "strides_per_minute"},
    SportType.HIKING: {"spm", "strides_per_minute"},
    SportType.SWIMMING: {"strokes_per_minute"},
    SportType.ROWING: {"strokes_per_minute"},
}


def cadence_issues(record: CanonicalRecord) -> list[QualityIssue]:
    out: list[QualityIssue] = []
    if isinstance(record, ActivityRecord):
        sem = record.cadence_semantic.value
        if record.avg_cadence.is_present:
            if sem == "unknown":
                out.append(_issue("CADENCE_SEMANTIC_UNKNOWN", "cadence_semantic"))
            elif record.avg_cadence.unit != CADENCE_UNITS[sem]:
                out.append(_issue("CADENCE_UNIT_MISMATCH", "avg_cadence", QualitySeverity.ERROR))
        allowed = _SPORT_CADENCE.get(record.sport)
        if allowed and sem != "unknown" and sem not in allowed:
            out.append(_issue("CADENCE_SEMANTIC_SPORT_MISMATCH", "cadence_semantic", QualitySeverity.ERROR))
        if record.avg_power.is_present and record.max_power.is_present:
            assert record.avg_power.value is not None and record.max_power.value is not None
            if record.avg_power.value > record.max_power.value:
                out.append(_issue("AVERAGE_EXCEEDS_MAXIMUM", "avg_power", QualitySeverity.ERROR))
    return out


# --- HC-SDK-049 Workout laps and splits -----------------------------------------------------------
def lap_issues(record: CanonicalRecord) -> list[QualityIssue]:
    if not isinstance(record, WorkoutRecord) or not record.laps:
        return []
    out: list[QualityIssue] = []
    starts = [lap.interval.start.utc for lap in record.laps]
    if starts != sorted(starts):
        out.append(_issue("LAPS_NOT_CHRONOLOGICAL", "laps"))
    if record.interval.end is not None:
        for i, lap in enumerate(record.laps):
            if lap.interval.start.utc < record.interval.start.utc or (
                lap.interval.end is not None and lap.interval.end.utc > record.interval.end.utc
            ):
                out.append(_issue("LAP_OUTSIDE_WORKOUT", f"laps[{i}]"))
                break
    return out


def lap_totals_consistency(workout: WorkoutRecord, activity: ActivityRecord) -> list[QualityIssue]:
    """Compare reported lap totals with reported session totals. Reports; never corrects."""
    out: list[QualityIssue] = []
    dists = [lap.distance.value for lap in workout.laps]
    if dists and all(d is not None for d in dists) and activity.distance.value is not None:
        total = sum(d for d in dists if d is not None)
        if abs(total - activity.distance.value) > max(10.0, 0.02 * activity.distance.value):
            out.append(_issue("LAP_DISTANCE_MISMATCH", "laps"))
    return out


def domain_issues(record: CanonicalRecord) -> list[QualityIssue]:
    out: list[QualityIssue] = []
    if isinstance(record, ActivityRecord):
        out.extend(running_issues(record))
    out.extend(heart_rate_issues(record))
    out.extend(energy_issues(record))
    out.extend(gps_issues(record))
    out.extend(cadence_issues(record))
    out.extend(lap_issues(record))
    return out
