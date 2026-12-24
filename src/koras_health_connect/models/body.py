"""Unified body measurement schema (HC-SDK-065).

One ``BodyMeasurement`` per reported metric with value, unit, method and observation time.
Composition measures from different methods are not conflated; no clinical status is inferred.
"""

from __future__ import annotations

from enum import StrEnum
from typing import ClassVar, Literal, Self

from pydantic import model_validator

from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.models.base import MISSING, CanonicalRecord, SourceLabel
from koras_health_connect.models.values import MeasuredValue
from koras_health_connect.normalization.units import Dimension, dimension_of
from koras_health_connect.privacy.classification import Sensitivity


class BodyMetric(StrEnum):
    WEIGHT = "weight"
    HEIGHT = "height"
    BMI = "bmi"
    BODY_FAT_PERCENT = "body_fat_percent"
    LEAN_MASS = "lean_mass"
    MUSCLE_MASS = "muscle_mass"
    BONE_MASS = "bone_mass"
    BODY_WATER_PERCENT = "body_water_percent"
    VISCERAL_FAT_RATING = "visceral_fat_rating"
    OTHER = "other"


#: Required canonical dimension per metric (None = dimensionless/score).
EXPECTED_DIMENSION: dict[BodyMetric, Dimension | None] = {
    BodyMetric.WEIGHT: Dimension.MASS,
    BodyMetric.HEIGHT: Dimension.LENGTH,
    BodyMetric.BMI: Dimension.SCORE,
    BodyMetric.BODY_FAT_PERCENT: Dimension.PERCENT,
    BodyMetric.LEAN_MASS: Dimension.MASS,
    BodyMetric.MUSCLE_MASS: Dimension.MASS,
    BodyMetric.BONE_MASS: Dimension.MASS,
    BodyMetric.BODY_WATER_PERCENT: Dimension.PERCENT,
    BodyMetric.VISCERAL_FAT_RATING: Dimension.SCORE,
    BodyMetric.OTHER: None,
}


class BodyMeasurement(CanonicalRecord):
    RECORD_TYPE: ClassVar[str] = "body"
    CATEGORY: ClassVar[DataCategory] = DataCategory.BODY

    record_type: Literal["body"] = "body"
    metric: BodyMetric
    source_metric_name: SourceLabel | None = None
    value: MeasuredValue = MISSING
    method: SourceLabel | None = None  # e.g. "bia", "dexa", "scale"; None = unknown

    @model_validator(mode="after")
    def _units(self) -> Self:
        expected = EXPECTED_DIMENSION[self.metric]
        if self.value.is_present and expected is not None:
            assert self.value.unit is not None
            if dimension_of(self.value.unit) is not expected:
                raise ValueError("unit incompatible with body metric")
        if self.value.is_present and self.value.value is not None and self.value.value < 0:
            raise ValueError("body measurement must not be negative")
        if self.metric is BodyMetric.OTHER and not self.source_metric_name:
            raise ValueError("metric 'other' requires source_metric_name")
        return self

    CLASSIFICATION_RULES: ClassVar[tuple[tuple[str, Sensitivity], ...]] = (
        ("record_type", Sensitivity.OPERATIONAL),
        ("metric", Sensitivity.HEALTH),
        ("source_metric_name", Sensitivity.HEALTH),
        ("value.*", Sensitivity.HEALTH),
        ("method", Sensitivity.HEALTH),
    )
