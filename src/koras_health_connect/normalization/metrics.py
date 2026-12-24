"""Domain metric rules and helpers (HC-SDK-026..050).

These functions interpret canonical records without computing coaching, predictions or derived
scores. Each returns value-free ``QualityIssue`` lists or plain projections of source-reported data.
``domain_issues`` is invoked by ``normalization.quality.validate_record``.
"""

from __future__ import annotations

import itertools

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


# --- HC-SDK-027..031 Walking, cycling, swimming, strength, multisport -------------------------------
WALK_MAX_AVG_SPEED = 3.5  # m/s; above this a "walk" is likely mislabelled (data quality only)


def activity_type_issues(record: CanonicalRecord) -> list[QualityIssue]:
    out: list[QualityIssue] = []
    if isinstance(record, ActivityRecord):
        a = record
        if (
            a.sport in (SportType.WALKING, SportType.HIKING)
            and a.avg_speed.value is not None
            and a.avg_speed.value > WALK_MAX_AVG_SPEED
        ):
            out.append(_issue("WALK_SPEED_IMPLAUSIBLE", "avg_speed"))
        if a.sport is SportType.SWIMMING:
            env = a.swim_environment
            if a.pool_length.is_present and env is not None and env.value == "open_water":
                out.append(_issue("POOL_LENGTH_IN_OPEN_WATER", "pool_length", QualitySeverity.ERROR))
            if env is None or env.value == "unknown":
                out.append(_issue("SWIM_ENVIRONMENT_UNKNOWN", "swim_environment"))
    if isinstance(record, WorkoutRecord):
        w = record
        if w.swim_lengths:
            lengths = [sl.length.value for sl in w.swim_lengths]
            if any(v is not None and v <= 0 for v in lengths):
                out.append(_issue("SWIM_LENGTH_NOT_POSITIVE", "swim_lengths", QualitySeverity.ERROR))
            if len({round(v, 3) for v in lengths if v is not None}) > 1:
                out.append(_issue("SWIM_LENGTHS_INCONSISTENT", "swim_lengths"))
        for i, st in enumerate(w.strength_sets):
            if st.load.is_present and st.load.unit != "kg":
                out.append(_issue("STRENGTH_LOAD_NOT_MASS", f"strength_sets[{i}]", QualitySeverity.ERROR))
                break
        if w.strength_sets and [s.index for s in w.strength_sets] != sorted({s.index for s in w.strength_sets}):
            out.append(_issue("STRENGTH_SET_ORDER", "strength_sets"))
        if w.cadence_semantic.value == "rpm" and w.route == () and any(s.power for s in w.samples):
            pass  # indoor cycling without GPS is valid; nothing to flag
    return out


def swim_distance_consistency(activity: ActivityRecord, workout: WorkoutRecord) -> list[QualityIssue]:
    """Compare reported lengths with reported distance; pool length is never used to invent distance."""
    vals = [sl.length.value for sl in workout.swim_lengths]
    if not vals or any(v is None for v in vals) or activity.distance.value is None:
        return []
    if abs(sum(v for v in vals if v is not None) - activity.distance.value) > 1.0:
        return [_issue("SWIM_DISTANCE_MISMATCH", "swim_lengths")]
    return []


def multisport_issues(parent: ActivityRecord, legs: list[ActivityRecord]) -> list[QualityIssue]:
    """Validate a multisport session and its legs. Totals are never summed or invented."""
    out: list[QualityIssue] = []
    if parent.sport is not SportType.MULTISPORT:
        out.append(_issue("PARENT_NOT_MULTISPORT", "sport", QualitySeverity.ERROR))
    for leg in legs:
        if leg.parent_activity_id != parent.record_id:
            out.append(_issue("LEG_PARENT_MISMATCH", "parent_activity_id", QualitySeverity.ERROR))
    ordered = sorted(legs, key=lambda x: x.leg_index if x.leg_index is not None else -1)
    if [x.leg_index for x in ordered] != list(range(len(ordered))):
        out.append(_issue("LEG_INDEX_GAP", "leg_index"))
    for a, b in itertools.pairwise(ordered):
        if a.interval.end is not None and b.interval.start.utc < a.interval.end.utc:
            out.append(_issue("LEG_OVERLAP", "legs"))
            break
    if parent.interval.end is not None:
        for leg in ordered:
            if leg.interval.start.utc < parent.interval.start.utc or (
                leg.interval.end is not None and leg.interval.end.utc > parent.interval.end.utc
            ):
                out.append(_issue("LEG_OUTSIDE_SESSION", "legs"))
                break
    return out


# --- HC-SDK-033..044, 046 Wellness metrics ---------------------------------------------------------
class MetricRule(ContractModel):
    units: frozenset[str]
    kinds: frozenset[str] = frozenset({"sample", "aggregate"})
    method_expected: bool = False
    scale_required: bool = False
    window_required: bool = False


SCORE = frozenset({"score"})
METRIC_RULES: dict[str, MetricRule] = {
    "heart_rate": MetricRule(units=frozenset({"bpm"})),
    "resting_heart_rate": MetricRule(
        units=frozenset({"bpm"}), kinds=frozenset({"aggregate"}), window_required=True, method_expected=True
    ),
    "hrv": MetricRule(units=frozenset({"hrv_ms"}), method_expected=True, window_required=True),
    "vo2_max": MetricRule(units=frozenset({"mL/kg/min"}), method_expected=True),
    "recovery_score": MetricRule(units=SCORE, scale_required=True, window_required=True),
    "readiness_score": MetricRule(units=SCORE, scale_required=True, window_required=True),
    "stress": MetricRule(units=SCORE, scale_required=True),
    "blood_oxygen": MetricRule(units=frozenset({"%"})),
    "respiratory_rate": MetricRule(units=frozenset({"breaths/min"})),
    "steps": MetricRule(units=frozenset({"count"}), kinds=frozenset({"aggregate"}), window_required=True),
    "training_load": MetricRule(units=SCORE, method_expected=True, scale_required=True, window_required=True),
    "hydration": MetricRule(units=frozenset({"mL"})),
    "nutrition_energy": MetricRule(units=frozenset({"kcal"})),
    "nutrition_protein": MetricRule(units=frozenset({"g"})),
    "nutrition_carbohydrate": MetricRule(units=frozenset({"g"})),
    "nutrition_fat": MetricRule(units=frozenset({"g"})),
}
HRV_METHODS = frozenset({"rmssd", "sdnn", "lnrmssd"})


def wellness_issues(record: CanonicalRecord) -> list[QualityIssue]:
    from koras_health_connect.models import WellnessObservation

    if not isinstance(record, WellnessObservation):
        return []
    rule = METRIC_RULES.get(record.metric.value)
    if rule is None:
        return []
    out: list[QualityIssue] = []
    if record.value.is_present and record.value.unit not in rule.units:
        out.append(_issue("METRIC_UNIT_MISMATCH", "value", QualitySeverity.ERROR))
    if record.kind.value not in rule.kinds:
        out.append(_issue("METRIC_KIND_UNEXPECTED", "kind", QualitySeverity.ERROR))
    if rule.method_expected and not record.method:
        out.append(_issue("METHOD_UNKNOWN", "method"))
    if record.metric.value == "hrv" and record.method and record.method.lower() not in HRV_METHODS:
        out.append(_issue("HRV_METHOD_UNRECOGNIZED", "method"))
    if rule.scale_required and record.scale is None:
        out.append(_issue("SCORE_WITHOUT_SCALE", "scale"))
    if rule.window_required and record.interval.end is None:
        out.append(_issue("WINDOW_MISSING", "interval", QualitySeverity.ERROR))
    is_intake = record.metric.value.startswith("nutrition_") or record.metric.value == "hydration"
    if is_intake and record.value.value is not None and record.value.value < 0:
        out.append(_issue("NEGATIVE_QUANTITY", "value", QualitySeverity.ERROR))
    if record.metric.value == "steps" and record.interval.start.local_date is None:
        out.append(_issue("MISSING_LOCAL_DAY", "interval.start"))
    return out


#: Metrics whose value depends on how it was measured: without a stated method they are never comparable.
METHOD_SENSITIVE = frozenset({"hrv", "vo2_max", "resting_heart_rate", "training_load"})


def comparable(a: CanonicalRecord, b: CanonicalRecord) -> bool:
    """True only when two observations measure the same thing the same way (same metric, unit, method,
    scale, kind, aggregation and source). Vendor scores, HRV methods and body-composition methods are never
    equated, and a method-sensitive metric with no stated method is comparable with nothing."""
    from koras_health_connect.models import BodyMeasurement, WellnessObservation

    if isinstance(a, WellnessObservation) and isinstance(b, WellnessObservation):
        if a.metric.value in METHOD_SENSITIVE and not (a.method and b.method):
            return False
        return (
            a.metric,
            a.value.unit,
            (a.method or "").lower(),
            a.scale,
            a.kind,
            a.aggregation,
            a.provenance.source_id,
        ) == (
            b.metric,
            b.value.unit,
            (b.method or "").lower(),
            b.scale,
            b.kind,
            b.aggregation,
            b.provenance.source_id,
        )
    if isinstance(a, BodyMeasurement) and isinstance(b, BodyMeasurement):
        return (a.metric, a.value.unit, (a.method or "").lower()) == (
            b.metric,
            b.value.unit,
            (b.method or "").lower(),
        ) and a.method is not None
    return False


class DailyTotalConflict(ContractModel):
    source_id: str
    local_date: str
    reason: str  # "multiple_totals" | "not_a_daily_window" | "not_a_sum"


def daily_totals(
    observations: list[CanonicalRecord], metric: str = "steps"
) -> tuple[dict[tuple[str, str], float], list[DailyTotalConflict]]:
    """Source-reported daily totals keyed by (source, local date), plus what could not be used.

    Only SUM aggregates whose window covers exactly one local day (22–26 h, allowing DST days) count.
    Totals from different sources are kept apart and never summed; several totals from one source for one
    day are reported as a conflict and none of them is chosen.
    """
    from koras_health_connect.models import Aggregation, ObservationKind, WellnessObservation

    out: dict[tuple[str, str], float] = {}
    conflicts: list[DailyTotalConflict] = []
    duplicated: set[tuple[str, str]] = set()
    for o in observations:
        if not isinstance(o, WellnessObservation) or o.metric.value != metric or o.value.value is None:
            continue
        day = o.interval.start.local_date
        if day is None:
            continue
        key = (o.provenance.source_id, day.isoformat())
        end = o.interval.end
        hours = (end.utc - o.interval.start.utc).total_seconds() / 3600 if end is not None else 0.0
        if o.kind is not ObservationKind.AGGREGATE or not 22 <= hours <= 26:
            conflicts.append(DailyTotalConflict(source_id=key[0], local_date=key[1], reason="not_a_daily_window"))
            continue
        if o.aggregation is not Aggregation.SUM:
            conflicts.append(DailyTotalConflict(source_id=key[0], local_date=key[1], reason="not_a_sum"))
            continue
        if key in out or key in duplicated:
            duplicated.add(key)
            out.pop(key, None)
            continue
        out[key] = o.value.value
    conflicts.extend(
        DailyTotalConflict(source_id=s, local_date=d, reason="multiple_totals") for s, d in sorted(duplicated)
    )
    return out, conflicts


# --- HC-SDK-036 Sleep duration and stages ----------------------------------------------------------
SLEEP_STAGE_VOCAB: dict[str, str] = {
    "awake": "awake",
    "wake": "awake",
    "light": "light",
    "core": "light",
    "n1": "light",
    "n2": "light",
    "deep": "deep",
    "n3": "deep",
    "slow_wave": "deep",
    "rem": "rem",
    "asleep": "asleep_unspecified",
    "sleeping": "asleep_unspecified",
    "out_of_bed": "out_of_bed",
}


def map_sleep_stage(label: str | None) -> str:
    """Traceable stage mapping; unknown labels → 'unknown' (the source label is kept by the caller)."""
    if not label:
        return "unknown"
    return SLEEP_STAGE_VOCAB.get(label.strip().lower().replace(" ", "_"), "unknown")


def sleep_issues(record: CanonicalRecord) -> list[QualityIssue]:
    from koras_health_connect.models import SleepSession

    if not isinstance(record, SleepSession):
        return []
    out: list[QualityIssue] = []
    if any(st.stage.value == "unknown" for st in record.stages):
        out.append(_issue("UNKNOWN_SLEEP_STAGE", "stages"))
    for st in record.stages:
        mapped = map_sleep_stage(st.source_label)
        if st.source_label and mapped not in ("unknown", st.stage.value):
            out.append(_issue("STAGE_LABEL_MAPPING_MISMATCH", "stages"))
            break
    asleep = sum(
        (st.interval.duration_seconds or 0)
        for st in record.stages
        if st.stage.value in ("light", "deep", "rem", "asleep_unspecified")
    )
    total = record.reported_total_sleep.value
    if record.stages and total is not None and abs(total - asleep) > 15 * 60:
        out.append(_issue("REPORTED_TOTAL_DIFFERS_FROM_STAGES", "reported_total_sleep"))
    return out


# --- HC-SDK-047 Running dynamics -------------------------------------------------------------------
DYNAMICS_RANGES = {
    "vertical_oscillation_mm": (20.0, 200.0),
    "ground_contact_time_ms": (100.0, 600.0),
    "stride_length_m": (0.3, 3.5),
}


def running_dynamics_issues(record: CanonicalRecord) -> list[QualityIssue]:
    if not isinstance(record, WorkoutRecord):
        return []
    for i, s in enumerate(record.samples):
        for name, (lo, hi) in DYNAMICS_RANGES.items():
            v = getattr(s, name)
            if v is not None and not lo <= v <= hi:
                return [_issue("RUNNING_DYNAMICS_OUT_OF_RANGE", f"samples[{i}].{name}", QualitySeverity.ERROR)]
    return []


# --- HC-SDK-050 Personal records and race results --------------------------------------------------
def performance_issues(record: CanonicalRecord) -> list[QualityIssue]:
    from koras_health_connect.models import PerformanceRecord
    from koras_health_connect.models.performance import DISTANCE_CATEGORIES

    if not isinstance(record, PerformanceRecord):
        return []
    out: list[QualityIssue] = []
    if record.timing_status.value in ("disputed", "unknown"):
        out.append(_issue("TIMING_NOT_CONFIRMED", "timing_status"))
    if record.distance_category != "unknown" and record.distance_category not in DISTANCE_CATEGORIES:
        out.append(_issue("DISTANCE_CATEGORY_UNSUPPORTED", "distance_category"))
    nominal = DISTANCE_CATEGORIES.get(record.distance_category)
    if nominal and record.distance.value is not None and abs(record.distance.value - nominal) > 0.02 * nominal:
        out.append(_issue("DISTANCE_CATEGORY_MISMATCH", "distance"))
    if record.elapsed_time.status.value == "missing":
        out.append(_issue("ELAPSED_TIME_MISSING", "elapsed_time"))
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
    out.extend(activity_type_issues(record))
    out.extend(wellness_issues(record))
    out.extend(sleep_issues(record))
    out.extend(running_dynamics_issues(record))
    out.extend(performance_issues(record))
    return out
