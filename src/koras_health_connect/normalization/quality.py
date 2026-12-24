"""Data quality validation (HC-SDK-069).

Structural validation is done by the schemas; this module adds semantic checks (temporal bounds,
plausibility ranges, hierarchy consistency) and returns a ``QualityReport`` of structured
issues. Issues carry codes and field paths only, never values. A record whose report is
INVALID must not be treated as a trusted canonical record (``ensure_trusted``).

Plausibility ranges are data-quality guards for sensor/transcription errors, not medical
judgements.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError

from koras_health_connect.core.errors import ContractValidationError
from koras_health_connect.core.errors import safe_error_location as safe_loc
from koras_health_connect.models.activity import ActivityRecord
from koras_health_connect.models.base import (
    CanonicalRecord,
    QualityIssue,
    QualityReport,
    QualitySeverity,
    QualityStatus,
)
from koras_health_connect.models.body import BodyMeasurement, BodyMetric
from koras_health_connect.models.sleep import SleepSession
from koras_health_connect.models.values import MeasuredValue
from koras_health_connect.models.wellness import WellnessMetric, WellnessObservation
from koras_health_connect.models.workout import WorkoutRecord

#: (min, max) in canonical units. Outside → ERROR.
PLAUSIBLE: dict[str, tuple[float, float]] = {
    "heart_rate": (20.0, 260.0),
    "speed": (0.0, 120.0),
    "power": (0.0, 3000.0),
    "cadence": (0.0, 300.0),
    "altitude": (-500.0, 9000.0),
    "temperature": (-60.0, 70.0),
    "blood_oxygen": (50.0, 100.0),
    "respiratory_rate": (2.0, 80.0),
    "percent": (0.0, 100.0),
    "weight": (1.0, 700.0),
    "height": (0.3, 2.8),
    "energy_session": (0.0, 50_000.0),
    "steps_day": (0.0, 500_000.0),
    "hrv_ms": (0.1, 1000.0),  # also covers lnRMSSD-scaled values
    "vo2_max": (5.0, 100.0),
    "energy_day": (0.0, 50_000.0),
    "distance_day": (0.0, 1_000_000.0),
    "minutes_day": (0.0, 1440.0),
    "floors_day": (0.0, 10_000.0),
}
MAX_ACTIVITY_DURATION = timedelta(days=10)
FUTURE_TOLERANCE = timedelta(days=1)
_ONE_SECOND = timedelta(seconds=1)


class _Collector:
    """Collects issues with O(1) adds.

    Storage is capped, but error *detection* is not: ``has_error`` is set for every error even
    when the issue is not stored, so truncation never fails open. Errors and warnings are kept
    in separate lists; warnings are only stored while capacity remains after errors.
    """

    MAX_STORED = 255

    def __init__(self) -> None:
        self.errors: list[QualityIssue] = []
        self.warnings: list[QualityIssue] = []
        self.has_error = False
        self.dropped = 0
        self.stopped_early = False

    @property
    def issues(self) -> list[QualityIssue]:
        room = max(0, self.MAX_STORED - len(self.errors))
        return self.errors + self.warnings[:room]

    @property
    def truncated(self) -> bool:
        return self.dropped > 0 or self.stopped_early or len(self.errors) + len(self.warnings) > self.MAX_STORED

    @property
    def errors_full(self) -> bool:
        return len(self.errors) >= self.MAX_STORED

    def add(self, code: str, path: str, severity: QualitySeverity = QualitySeverity.ERROR) -> None:
        if severity is QualitySeverity.ERROR:
            self.has_error = True
            if self.errors_full:
                self.dropped += 1
                return
            self.errors.append(QualityIssue(code=code, path=path[:128], severity=severity))
        else:
            if len(self.warnings) >= self.MAX_STORED:
                self.dropped += 1
                return
            self.warnings.append(QualityIssue(code=code, path=path[:128], severity=severity))

    def range(self, mv: MeasuredValue | float | None, key: str, path: str) -> None:
        value = mv.value if isinstance(mv, MeasuredValue) else mv
        if value is None:
            return
        lo, hi = PLAUSIBLE[key]
        if not lo <= value <= hi:
            self.add("OUT_OF_RANGE", path)


def _temporal(record: CanonicalRecord, c: _Collector, now: datetime) -> None:
    start = record.interval.start
    if start.utc_is_assumed or (record.interval.end is not None and record.interval.end.utc_is_assumed):
        c.add("ZONE_UNKNOWN", "interval", QualitySeverity.WARNING)
    if (start.utc - now) > FUTURE_TOLERANCE:
        c.add("FUTURE_TIMESTAMP", "interval.start")


def _activity(a: ActivityRecord, c: _Collector) -> None:
    for name in ("avg_heart_rate", "max_heart_rate"):
        c.range(getattr(a, name), "heart_rate", name)
    for name in ("avg_speed", "max_speed"):
        c.range(getattr(a, name), "speed", name)
    for name in ("avg_power", "max_power"):
        c.range(getattr(a, name), "power", name)
    c.range(a.avg_cadence, "cadence", "avg_cadence")
    for name in ("active_energy", "total_energy"):
        c.range(getattr(a, name), "energy_session", name)
    if a.elapsed_time.is_present and a.moving_time.is_present:
        assert a.elapsed_time.value is not None and a.moving_time.value is not None
        if a.moving_time.value > a.elapsed_time.value + 1:
            c.add("MOVING_EXCEEDS_ELAPSED", "moving_time", QualitySeverity.WARNING)
    if a.active_energy.is_present and a.total_energy.is_present:
        assert a.active_energy.value is not None and a.total_energy.value is not None
        if a.active_energy.value > a.total_energy.value + 1:
            c.add("ACTIVE_EXCEEDS_TOTAL_ENERGY", "active_energy", QualitySeverity.WARNING)
    if a.avg_heart_rate.is_present and a.max_heart_rate.is_present:
        assert a.avg_heart_rate.value is not None and a.max_heart_rate.value is not None
        if a.avg_heart_rate.value > a.max_heart_rate.value:
            c.add("AVERAGE_EXCEEDS_MAXIMUM", "avg_heart_rate")
    dur = a.interval.duration_seconds
    if dur is not None and dur > MAX_ACTIVITY_DURATION.total_seconds():
        c.add("DURATION_IMPLAUSIBLE", "interval", QualitySeverity.WARNING)
    if a.elapsed_time.value is not None and dur is not None and a.elapsed_time.value > dur + 60:
        c.add("ELAPSED_EXCEEDS_INTERVAL", "elapsed_time", QualitySeverity.WARNING)


def _workout(w: WorkoutRecord, c: _Collector) -> None:
    start = w.interval.start.utc
    end = w.interval.end.utc if w.interval.end else None
    last = None
    for i, s in enumerate(w.samples):
        p = f"samples[{i}]"
        if last is not None and s.time.utc < last:
            c.add("SAMPLES_UNORDERED", "samples", QualitySeverity.WARNING)
        last = s.time.utc
        if (start - s.time.utc) > _ONE_SECOND or (end is not None and (s.time.utc - end) > _ONE_SECOND):
            c.add("SAMPLE_OUTSIDE_INTERVAL", p, QualitySeverity.WARNING)
        c.range(s.heart_rate, "heart_rate", f"{p}.heart_rate")
        c.range(s.speed, "speed", f"{p}.speed")
        c.range(s.power, "power", f"{p}.power")
        c.range(s.cadence, "cadence", f"{p}.cadence")
        c.range(s.altitude, "altitude", f"{p}.altitude")
        c.range(s.temperature, "temperature", f"{p}.temperature")
        if s.distance is not None and s.distance < 0:
            c.add("OUT_OF_RANGE", f"{p}.distance")
        if c.errors_full and i < len(w.samples) - 1:
            c.stopped_early = True
            break  # verdict is already INVALID and storage is full of errors
    prev_end = None
    for i, lap in enumerate(w.laps):
        if prev_end is not None and lap.interval.start.utc < prev_end:
            c.add("LAP_OVERLAP", f"laps[{i}]", QualitySeverity.WARNING)
        prev_end = lap.interval.end.utc if lap.interval.end else prev_end
    for i, pt in enumerate(w.route):
        if pt.latitude == 0.0 and pt.longitude == 0.0:
            c.add("NULL_ISLAND_COORDINATE", f"route[{i}]", QualitySeverity.WARNING)
            break


def _wellness(o: WellnessObservation, c: _Collector) -> None:
    key = {
        WellnessMetric.HEART_RATE: "heart_rate",
        WellnessMetric.RESTING_HEART_RATE: "heart_rate",
        WellnessMetric.BLOOD_OXYGEN: "blood_oxygen",
        WellnessMetric.RESPIRATORY_RATE: "respiratory_rate",
        WellnessMetric.HRV: "hrv_ms",
        WellnessMetric.VO2_MAX: "vo2_max",
        WellnessMetric.ACTIVE_ENERGY: "energy_day",
        WellnessMetric.TOTAL_ENERGY: "energy_day",
        WellnessMetric.BASAL_ENERGY: "energy_day",
        WellnessMetric.DAILY_DISTANCE: "distance_day",
        WellnessMetric.ACTIVE_MINUTES: "minutes_day",
        WellnessMetric.FLOORS: "floors_day",
    }.get(o.metric)
    if key:
        c.range(o.value, key, "value")
    if o.metric is WellnessMetric.STEPS and o.value.is_present:
        assert o.value.value is not None
        if o.value.value < 0 or o.value.value != int(o.value.value):
            c.add("STEPS_NOT_NON_NEGATIVE_INTEGER", "value")
        c.range(o.value, "steps_day", "value")
    if o.scale is not None and o.value.is_present and o.value.value is not None:
        lo, hi = o.scale.minimum, o.scale.maximum
        if (lo is not None and o.value.value < lo) or (hi is not None and o.value.value > hi):
            c.add("OUTSIDE_SOURCE_SCALE", "value")
    if o.metric in (WellnessMetric.HRV, WellnessMetric.VO2_MAX) and not o.method:
        c.add("METHOD_UNKNOWN", "method", QualitySeverity.WARNING)


def _sleep(s: SleepSession, c: _Collector) -> None:
    stages = sorted(s.stages, key=lambda st: st.interval.start.utc)
    for a, b in itertools.pairwise(stages):
        assert a.interval.end is not None
        if b.interval.start.utc < a.interval.end.utc:
            c.add("STAGE_OVERLAP", "stages", QualitySeverity.WARNING)
            break
    if any(
        b.interval.start.utc > a.interval.end.utc  # type: ignore[union-attr]
        for a, b in itertools.pairwise(stages)
    ):
        c.add("STAGE_GAP", "stages", QualitySeverity.WARNING)


def _body(b: BodyMeasurement, c: _Collector) -> None:
    if b.metric is BodyMetric.WEIGHT:
        c.range(b.value, "weight", "value")
    elif b.metric is BodyMetric.HEIGHT:
        c.range(b.value, "height", "value")
    elif b.metric in (BodyMetric.BODY_FAT_PERCENT, BodyMetric.BODY_WATER_PERCENT):
        c.range(b.value, "percent", "value")
    if b.method is None and b.metric not in (BodyMetric.WEIGHT, BodyMetric.HEIGHT):
        c.add("METHOD_UNKNOWN", "method", QualitySeverity.WARNING)


_SAMPLE_RANGES = {
    "heart_rate": "heart_rate",
    "speed": "speed",
    "power": "power",
    "cadence": "cadence",
    "altitude": "altitude",
    "temperature": "temperature",
}
_LAP_RANGES = {
    "avg_heart_rate": "heart_rate",
    "max_heart_rate": "heart_rate",
    "avg_speed": "speed",
    "avg_power": "power",
    "avg_cadence": "cadence",
}


def sanitize_samples[R: CanonicalRecord](record: R) -> tuple[R, int]:
    """Remove implausible individual sample/lap values instead of discarding the whole record (HC-SDK-032).

    Out-of-range sample readings (including a zero heart rate) are cleared to ``None`` and out-of-range lap
    summaries become ``INVALID`` measured values; the change is recorded as a lineage step so the record
    states that values were removed. Returns the record and the number of values removed.
    """
    if not isinstance(record, WorkoutRecord):
        return record, 0
    removed = 0
    samples = []
    for s in record.samples:
        changes: dict[str, Any] = {}
        for name, key in _SAMPLE_RANGES.items():
            v = getattr(s, name)
            lo, hi = PLAUSIBLE[key]
            if v is not None and (not lo <= v <= hi or (name == "heart_rate" and v == 0)):
                changes[name] = None
        if s.distance is not None and s.distance < 0:
            changes["distance"] = None
        removed += len(changes)
        samples.append(s.model_copy(update=changes) if changes else s)
    laps = []
    for lap in record.laps:
        changes = {}
        for name, key in _LAP_RANGES.items():
            mv = getattr(lap, name)
            lo, hi = PLAUSIBLE[key]
            if mv.value is not None and not lo <= mv.value <= hi:
                changes[name] = MeasuredValue.invalid(mv.original_value, mv.original_unit)
        removed += len(changes)
        laps.append(lap.validated_copy(**changes) if changes else lap)
    if not removed:
        return record, 0
    from koras_health_connect._version import __version__
    from koras_health_connect.models.provenance import TransformationStep

    step = TransformationStep(
        step="quality.values_removed",
        component="normalization.quality",
        component_version=__version__,
        note=f"{removed} implausible values removed",
    )
    return record.validated_copy(
        samples=tuple(samples), laps=tuple(laps), provenance=record.provenance.with_step(step)
    ), removed


def validate_record(record: CanonicalRecord, *, now: datetime | None = None) -> QualityReport:
    """Run semantic checks and return a deterministic report (issues sorted by path, code).

    ``now`` defaults to the current UTC time so the future-timestamp check always runs.
    """
    now = now or datetime.now(UTC)
    c = _Collector()
    _temporal(record, c, now)
    if isinstance(record, ActivityRecord):
        _activity(record, c)
    elif isinstance(record, WorkoutRecord):
        _workout(record, c)
    elif isinstance(record, WellnessObservation):
        _wellness(record, c)
    elif isinstance(record, SleepSession):
        _sleep(record, c)
    elif isinstance(record, BodyMeasurement):
        _body(record, c)
    from koras_health_connect.normalization.metrics import domain_issues

    for issue in domain_issues(record):
        c.add(issue.code, issue.path, issue.severity)
    collected = c.issues
    if c.truncated:
        marker = QualityIssue(code="ISSUES_TRUNCATED", path="<root>", severity=QualitySeverity.WARNING)
        collected = [*collected[: _Collector.MAX_STORED - 1], marker]
    issues = tuple(sorted(set(collected), key=lambda i: (i.path, i.code, i.severity.value)))
    if c.has_error:
        status = QualityStatus.INVALID
    elif issues:
        status = QualityStatus.WARNING
    else:
        status = QualityStatus.VALID
    return QualityReport(status=status, issues=issues)


def apply_quality[R: CanonicalRecord](record: R, *, now: datetime | None = None) -> R:
    """Return a copy of ``record`` with its quality report populated."""
    return record.validated_copy(quality=validate_record(record, now=now))


def ensure_trusted(record: CanonicalRecord, *, now: datetime | None = None) -> None:
    """Raise HC-VAL-001 unless the stored report *and* a fresh re-validation both pass.

    The stored ``quality`` field is never trusted on its own, since it may come from input.
    """
    fresh = validate_record(record, now=now)
    ok = (QualityStatus.VALID, QualityStatus.WARNING)
    if record.quality.status not in ok or fresh.status not in ok:
        record = record.validated_copy(quality=fresh) if fresh.status not in ok else record
        codes = ",".join(sorted({i.code for i in record.quality.issues}))[:256] or record.quality.status.value
        raise ContractValidationError("Record failed quality validation.", details={"codes": codes})


def validate_payload[R: CanonicalRecord](
    model: type[R], data: Any, *, now: datetime | None = None
) -> tuple[R | None, tuple[QualityIssue, ...]]:
    """Validate untrusted input against a schema without exposing values in the result."""
    try:
        record = model.model_validate(data)
    except ValidationError as exc:
        issues = tuple(
            QualityIssue(
                code="SCHEMA_" + str(e.get("type", "invalid")).upper()[:50].replace(".", "_"),
                path=safe_loc(e)[:128] or "<root>",
                severity=QualitySeverity.ERROR,
            )
            for e in exc.errors()[:64]
        )
        return None, issues
    # Caller-supplied quality is discarded and recomputed; semantic-check failures become issues.
    try:
        return apply_quality(record, now=now), ()
    except Exception:  # noqa: BLE001 - untrusted input must never raise past this boundary
        issue = QualityIssue(code="SEMANTIC_CHECK_FAILED", path="<root>", severity=QualitySeverity.ERROR)
        return None, (issue,)


def summarize(reports: Iterable[QualityReport]) -> dict[str, int]:
    out = {s.value: 0 for s in QualityStatus}
    for r in reports:
        out[r.status.value] += 1
    return out
