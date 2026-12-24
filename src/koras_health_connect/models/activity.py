"""Unified activity / session schema (HC-SDK-061).

An ``ActivityRecord`` summarizes one session as reported by the source: sport, timing,
optional totals and relationships (multisport parent/leg, linked workout detail). It never
contains computed coaching, predictions or invented totals.
"""

from __future__ import annotations

from enum import StrEnum
from typing import ClassVar, Literal, Self

from pydantic import Field, model_validator

from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.models.base import MISSING, CanonicalRecord, SourceLabel
from koras_health_connect.models.values import MeasuredValue
from koras_health_connect.privacy.classification import Sensitivity


class SportType(StrEnum):
    RUNNING = "running"
    WALKING = "walking"
    HIKING = "hiking"
    CYCLING = "cycling"
    SWIMMING = "swimming"
    STRENGTH = "strength"
    MULTISPORT = "multisport"
    TRANSITION = "transition"
    ROWING = "rowing"
    OTHER = "other"  # known to the source but not mapped to a canonical sport
    UNKNOWN = "unknown"  # source did not say


class SwimEnvironment(StrEnum):
    POOL = "pool"
    OPEN_WATER = "open_water"
    UNKNOWN = "unknown"


class CadenceSemantic(StrEnum):
    RPM = "rpm"  # revolutions per minute (cycling)
    SPM = "spm"  # steps per minute (running/walking)
    STRIDES_PER_MINUTE = "strides_per_minute"  # one stride = two steps (e.g. FIT running cadence)
    STROKES_PER_MINUTE = "strokes_per_minute"  # swimming/rowing
    UNKNOWN = "unknown"


class ActivityRecord(CanonicalRecord):
    RECORD_TYPE: ClassVar[str] = "activity"
    CATEGORY: ClassVar[DataCategory] = DataCategory.ACTIVITY

    record_type: Literal["activity"] = "activity"
    sport: SportType = SportType.UNKNOWN
    source_sport: SourceLabel | None = None
    sub_sport: SourceLabel | None = None
    indoor: bool | None = None
    elapsed_time: MeasuredValue = MISSING
    moving_time: MeasuredValue = MISSING
    distance: MeasuredValue = MISSING
    active_energy: MeasuredValue = MISSING
    total_energy: MeasuredValue = MISSING
    avg_heart_rate: MeasuredValue = MISSING
    max_heart_rate: MeasuredValue = MISSING
    avg_speed: MeasuredValue = MISSING
    max_speed: MeasuredValue = MISSING
    avg_power: MeasuredValue = MISSING
    max_power: MeasuredValue = MISSING
    avg_cadence: MeasuredValue = MISSING
    cadence_semantic: CadenceSemantic = CadenceSemantic.UNKNOWN
    total_ascent: MeasuredValue = MISSING
    total_descent: MeasuredValue = MISSING
    swim_environment: SwimEnvironment | None = None
    pool_length: MeasuredValue = MISSING
    parent_activity_id: str | None = None
    leg_index: int | None = Field(default=None, ge=0, le=64)
    workout_id: str | None = None

    @property
    def required_categories(self) -> frozenset[DataCategory]:
        cats = set(super().required_categories)
        if self.avg_heart_rate.carries_data or self.max_heart_rate.carries_data:
            cats.add(DataCategory.HEART_RATE)
        if self.active_energy.carries_data or self.total_energy.carries_data:
            cats.add(DataCategory.ENERGY)
        return frozenset(cats)

    @model_validator(mode="after")
    def _structure(self) -> Self:
        for name in ("elapsed_time", "moving_time", "distance", "total_ascent", "total_descent", "pool_length"):
            mv = getattr(self, name)
            if mv.is_present and mv.value < 0:
                raise ValueError(f"{name} must not be negative")
        if (self.leg_index is None) != (self.parent_activity_id is None):
            raise ValueError("leg_index and parent_activity_id must be set together")
        if self.parent_activity_id == self.record_id:
            raise ValueError("activity cannot be its own parent")
        if self.pool_length.is_present and self.sport is not SportType.SWIMMING:
            raise ValueError("pool_length only applies to swimming")
        return self

    CLASSIFICATION_RULES: ClassVar[tuple[tuple[str, Sensitivity], ...]] = (
        ("record_type", Sensitivity.OPERATIONAL),
        ("sport", Sensitivity.HEALTH),
        ("source_sport", Sensitivity.HEALTH),
        ("sub_sport", Sensitivity.HEALTH),
        ("indoor", Sensitivity.HEALTH),
        ("swim_environment", Sensitivity.HEALTH),
        ("cadence_semantic", Sensitivity.OPERATIONAL),
        # Record-link identifiers are IDENTITY so they never leave via AI/export projections.
        ("parent_activity_id", Sensitivity.IDENTITY),
        ("leg_index", Sensitivity.OPERATIONAL),
        ("workout_id", Sensitivity.IDENTITY),
        ("*.status", Sensitivity.HEALTH),
        ("*.value", Sensitivity.HEALTH),
        ("*.unit", Sensitivity.HEALTH),
        ("*.original_value", Sensitivity.HEALTH),
        ("*.original_unit", Sensitivity.HEALTH),
    )
