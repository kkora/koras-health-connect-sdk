"""Unified wellness observation schema (HC-SDK-062).

A ``WellnessObservation`` is one reported metric value: either a point sample or an aggregate
over a window. Unknown values stay MISSING (never zero). Methods (e.g. RMSSD vs SDNN) and
source-specific score scales are preserved and never treated as interchangeable.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, ClassVar, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.models.base import MISSING, CanonicalRecord, ScoreScale, SourceLabel
from koras_health_connect.models.values import MeasuredValue
from koras_health_connect.privacy.classification import Sensitivity


class WellnessMetric(StrEnum):
    HEART_RATE = "heart_rate"
    RESTING_HEART_RATE = "resting_heart_rate"
    HRV = "hrv"
    VO2_MAX = "vo2_max"
    RECOVERY_SCORE = "recovery_score"
    READINESS_SCORE = "readiness_score"
    STRESS = "stress"
    BLOOD_OXYGEN = "blood_oxygen"
    RESPIRATORY_RATE = "respiratory_rate"
    STEPS = "steps"
    ACTIVE_ENERGY = "active_energy"
    TOTAL_ENERGY = "total_energy"
    BASAL_ENERGY = "basal_energy"
    DAILY_DISTANCE = "daily_distance"
    ACTIVE_MINUTES = "active_minutes"
    FLOORS = "floors"
    TRAINING_LOAD = "training_load"
    HYDRATION = "hydration"
    NUTRITION_ENERGY = "nutrition_energy"
    NUTRITION_PROTEIN = "nutrition_protein"
    NUTRITION_CARBOHYDRATE = "nutrition_carbohydrate"
    NUTRITION_FAT = "nutrition_fat"
    OTHER = "other"


class ObservationKind(StrEnum):
    SAMPLE = "sample"
    AGGREGATE = "aggregate"


class Aggregation(StrEnum):
    POINT = "point"
    AVERAGE = "average"
    MINIMUM = "minimum"
    MAXIMUM = "maximum"
    SUM = "sum"
    LAST = "last"
    UNKNOWN = "unknown"


_ContextKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,31}$")]
_ContextVal = Annotated[str, StringConstraints(max_length=128)]

#: Metrics that are categorized as nutrition/energy instead of generic wellness.
_CATEGORY_BY_METRIC: dict[WellnessMetric, DataCategory] = {
    WellnessMetric.HEART_RATE: DataCategory.HEART_RATE,
    WellnessMetric.RESTING_HEART_RATE: DataCategory.HEART_RATE,
    WellnessMetric.HRV: DataCategory.HEART_RATE,
    WellnessMetric.ACTIVE_ENERGY: DataCategory.ENERGY,
    WellnessMetric.TOTAL_ENERGY: DataCategory.ENERGY,
    WellnessMetric.BASAL_ENERGY: DataCategory.ENERGY,
    WellnessMetric.HYDRATION: DataCategory.NUTRITION,
    WellnessMetric.NUTRITION_ENERGY: DataCategory.NUTRITION,
    WellnessMetric.NUTRITION_PROTEIN: DataCategory.NUTRITION,
    WellnessMetric.NUTRITION_CARBOHYDRATE: DataCategory.NUTRITION,
    WellnessMetric.NUTRITION_FAT: DataCategory.NUTRITION,
}


class WellnessObservation(CanonicalRecord):
    RECORD_TYPE: ClassVar[str] = "wellness"
    CATEGORY: ClassVar[DataCategory] = DataCategory.WELLNESS

    record_type: Literal["wellness"] = "wellness"
    metric: WellnessMetric
    source_metric_name: SourceLabel | None = None
    kind: ObservationKind
    aggregation: Aggregation = Aggregation.UNKNOWN
    value: MeasuredValue = MISSING
    method: SourceLabel | None = None  # e.g. "rmssd", "sdnn", "bia"; None = unknown
    scale: ScoreScale | None = None
    context: dict[_ContextKey, _ContextVal] = Field(default_factory=dict, max_length=16)

    @property
    def data_category(self) -> DataCategory:
        return _CATEGORY_BY_METRIC.get(self.metric, DataCategory.WELLNESS)

    @property
    def required_categories(self) -> frozenset[DataCategory]:
        cats = {self.data_category}
        if self.extensions:
            cats.add(DataCategory.PROVIDER_EXTENSION)
        return frozenset(cats)

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if self.kind is ObservationKind.SAMPLE and self.aggregation not in (Aggregation.POINT, Aggregation.UNKNOWN):
            raise ValueError("samples use point aggregation")
        if self.kind is ObservationKind.AGGREGATE and self.interval.end is None:
            raise ValueError("aggregates require a window end")
        if self.metric is WellnessMetric.OTHER and not self.source_metric_name:
            raise ValueError("metric 'other' requires source_metric_name")
        return self

    CLASSIFICATION_RULES: ClassVar[tuple[tuple[str, Sensitivity], ...]] = (
        ("record_type", Sensitivity.OPERATIONAL),
        ("kind", Sensitivity.OPERATIONAL),
        ("aggregation", Sensitivity.OPERATIONAL),
        ("metric", Sensitivity.HEALTH),
        ("source_metric_name", Sensitivity.HEALTH),
        ("value.*", Sensitivity.HEALTH),
        ("method", Sensitivity.HEALTH),
        ("scale.*", Sensitivity.HEALTH),
        ("context", Sensitivity.HEALTH),
    )
