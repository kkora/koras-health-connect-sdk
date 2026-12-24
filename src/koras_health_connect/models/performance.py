"""Personal records and race results (HC-SDK-050).

A ``PerformanceRecord`` preserves a source-reported personal record or race result: distance
category, distance, elapsed time, timing status and an optional link to the activity it came from.
Records are never inferred from arbitrary activities, no leaderboard is reconstructed and no
external results are scraped. Disputed or missing timing stays explicit.
"""

from __future__ import annotations

from enum import StrEnum
from typing import ClassVar, Literal, Self

from pydantic import model_validator

from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.models.base import MISSING, CanonicalRecord, SourceLabel
from koras_health_connect.models.values import MeasuredValue
from koras_health_connect.privacy.classification import Sensitivity


class PerformanceKind(StrEnum):
    PERSONAL_RECORD = "personal_record"
    RACE_RESULT = "race_result"


class TimingStatus(StrEnum):
    OFFICIAL = "official"  # reported by an event timing system via the source
    DEVICE = "device"  # measured by the athlete's device
    DISPUTED = "disputed"
    UNKNOWN = "unknown"


#: Standard distance categories with their nominal distances in metres (labels only; not used to infer).
DISTANCE_CATEGORIES: dict[str, float] = {
    "1k": 1000.0,
    "1mi": 1609.344,
    "5k": 5000.0,
    "10k": 10000.0,
    "half_marathon": 21097.5,
    "marathon": 42195.0,
}


class PerformanceRecord(CanonicalRecord):
    RECORD_TYPE: ClassVar[str] = "performance"
    CATEGORY: ClassVar[DataCategory] = DataCategory.ACTIVITY

    record_type: Literal["performance"] = "performance"
    kind: PerformanceKind
    sport_label: SourceLabel | None = None
    distance_category: SourceLabel = "unknown"
    distance: MeasuredValue = MISSING
    elapsed_time: MeasuredValue = MISSING
    timing_status: TimingStatus = TimingStatus.UNKNOWN
    event_name: SourceLabel | None = None
    activity_id: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.elapsed_time.is_present and (self.elapsed_time.value or 0) <= 0:
            raise ValueError("elapsed time must be positive")
        if self.distance.is_present and (self.distance.value or 0) <= 0:
            raise ValueError("distance must be positive")
        if self.activity_id == self.record_id:
            raise ValueError("performance record cannot reference itself")
        return self

    CLASSIFICATION_RULES: ClassVar[tuple[tuple[str, Sensitivity], ...]] = (
        ("record_type", Sensitivity.OPERATIONAL),
        ("kind", Sensitivity.HEALTH),
        ("sport_label", Sensitivity.HEALTH),
        ("distance_category", Sensitivity.HEALTH),
        ("distance.*", Sensitivity.HEALTH),
        ("elapsed_time.*", Sensitivity.HEALTH),
        ("timing_status", Sensitivity.HEALTH),
        ("event_name", Sensitivity.IDENTITY),  # an event name can locate a person in time and place
        ("activity_id", Sensitivity.IDENTITY),
    )
