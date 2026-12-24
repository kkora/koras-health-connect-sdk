"""Unified workout structure schema (HC-SDK-064).

A ``WorkoutRecord`` holds the detailed structure of one activity: laps, time-series samples,
an optional GPS route, swim lengths and strength sets. GPS and every sensor are optional;
absence is preserved. Sample values use the canonical units documented on ``Sample``.
"""

from __future__ import annotations

import math
from enum import StrEnum
from typing import ClassVar, Literal, Self

from pydantic import Field, field_validator, model_validator

from koras_health_connect.abstractions.contracts import ContractModel, DataCategory
from koras_health_connect.models.activity import CadenceSemantic
from koras_health_connect.models.base import MISSING, CanonicalRecord, SourceLabel
from koras_health_connect.models.values import Instant, MeasuredValue, TimeInterval
from koras_health_connect.privacy.classification import Sensitivity


class LapTrigger(StrEnum):
    MANUAL = "manual"
    DISTANCE = "distance"
    TIME = "time"
    POSITION = "position"
    HEART_RATE = "heart_rate"
    SESSION_END = "session_end"
    UNKNOWN = "unknown"


class Lap(ContractModel):
    index: int = Field(ge=0)
    source_lap_id: SourceLabel | None = None
    interval: TimeInterval
    trigger: LapTrigger = LapTrigger.UNKNOWN
    elapsed_time: MeasuredValue = MISSING
    moving_time: MeasuredValue = MISSING
    distance: MeasuredValue = MISSING
    energy: MeasuredValue = MISSING
    avg_heart_rate: MeasuredValue = MISSING
    max_heart_rate: MeasuredValue = MISSING
    avg_speed: MeasuredValue = MISSING
    avg_power: MeasuredValue = MISSING
    avg_cadence: MeasuredValue = MISSING


def _finite(v: float | None) -> float | None:
    if v is not None and not math.isfinite(v):
        raise ValueError("sample values must be finite")
    return v


class Sample(ContractModel):
    """One time-series sample. ``None`` = not reported. Units: bpm, W, cadence per workout
    semantic, m/s, m (distance), m (altitude), °C."""

    time: Instant
    heart_rate: float | None = None
    power: float | None = None
    cadence: float | None = None
    speed: float | None = None
    distance: float | None = None
    altitude: float | None = None
    temperature: float | None = None
    vertical_oscillation_mm: float | None = None
    ground_contact_time_ms: float | None = None
    stride_length_m: float | None = None

    _check = field_validator(
        "heart_rate",
        "power",
        "cadence",
        "speed",
        "distance",
        "altitude",
        "temperature",
        "vertical_oscillation_mm",
        "ground_contact_time_ms",
        "stride_length_m",
    )(classmethod(lambda cls, v: _finite(v)))


class TrackPoint(ContractModel):
    """Precise location. Classified LOCATION; excluded from default exports and AI disclosure."""

    time: Instant | None = None
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    altitude: float | None = None
    horizontal_accuracy: float | None = Field(default=None, ge=0.0)


class SwimLength(ContractModel):
    index: int = Field(ge=0)
    interval: TimeInterval
    stroke_type: SourceLabel | None = None
    strokes: int | None = Field(default=None, ge=0)
    length: MeasuredValue = MISSING


class StrengthSetType(StrEnum):
    ACTIVE = "active"
    REST = "rest"
    WARMUP = "warmup"
    UNKNOWN = "unknown"


class StrengthSet(ContractModel):
    index: int = Field(ge=0)
    set_type: StrengthSetType = StrengthSetType.UNKNOWN
    exercise_name: SourceLabel | None = None
    exercise_category: SourceLabel | None = None
    repetitions: int | None = Field(default=None, ge=0, le=10_000)
    load: MeasuredValue = MISSING
    duration: MeasuredValue = MISSING
    interval: TimeInterval | None = None


class WorkoutRecord(CanonicalRecord):
    RECORD_TYPE: ClassVar[str] = "workout"
    CATEGORY: ClassVar[DataCategory] = DataCategory.WORKOUT

    record_type: Literal["workout"] = "workout"
    activity_id: str
    cadence_semantic: CadenceSemantic = CadenceSemantic.UNKNOWN
    laps: tuple[Lap, ...] = Field(default=(), max_length=10_000)
    samples: tuple[Sample, ...] = Field(default=(), max_length=500_000)
    route: tuple[TrackPoint, ...] = Field(default=(), max_length=500_000)
    swim_lengths: tuple[SwimLength, ...] = Field(default=(), max_length=10_000)
    strength_sets: tuple[StrengthSet, ...] = Field(default=(), max_length=10_000)

    @property
    def required_categories(self) -> frozenset[DataCategory]:
        cats = set(super().required_categories)
        if self.route:
            cats.add(DataCategory.LOCATION)
        if any(s.heart_rate is not None for s in self.samples) or any(
            lap.avg_heart_rate.carries_data or lap.max_heart_rate.carries_data for lap in self.laps
        ):
            cats.add(DataCategory.HEART_RATE)
        if any(lap.energy.carries_data for lap in self.laps):
            cats.add(DataCategory.ENERGY)
        return frozenset(cats)

    @model_validator(mode="after")
    def _hierarchy(self) -> Self:
        indexes = [lap.index for lap in self.laps]
        if len(indexes) != len(set(indexes)):
            raise ValueError("duplicate lap index")
        if indexes != sorted(indexes):
            raise ValueError("laps must be ordered by index")
        if self.activity_id == self.record_id:
            raise ValueError("workout must reference a distinct activity record")
        return self

    CLASSIFICATION_RULES: ClassVar[tuple[tuple[str, Sensitivity], ...]] = (
        ("record_type", Sensitivity.OPERATIONAL),
        ("activity_id", Sensitivity.IDENTITY),
        ("laps[].source_lap_id", Sensitivity.IDENTITY),
        ("cadence_semantic", Sensitivity.OPERATIONAL),
        ("laps[].*", Sensitivity.HEALTH),
        ("samples[].*", Sensitivity.HEALTH),
        ("route[].*", Sensitivity.LOCATION),
        ("swim_lengths[].*", Sensitivity.HEALTH),
        ("strength_sets[].*", Sensitivity.HEALTH),
    )
