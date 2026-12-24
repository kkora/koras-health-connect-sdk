"""Unified sleep schema (HC-SDK-063).

A ``SleepSession`` holds the session interval, the source-reported stage intervals (with the
original stage label) and optional source-reported totals. Stages are never inferred; unknown
source labels map to ``SleepStageType.UNKNOWN`` while the label is preserved.
"""

from __future__ import annotations

from enum import StrEnum
from typing import ClassVar, Literal, Self

from pydantic import Field, model_validator

from koras_health_connect.abstractions.contracts import ContractModel, DataCategory
from koras_health_connect.models.base import MISSING, CanonicalRecord, SourceLabel
from koras_health_connect.models.values import MeasuredValue, TimeInterval
from koras_health_connect.privacy.classification import Sensitivity


class SleepStageType(StrEnum):
    AWAKE = "awake"
    LIGHT = "light"
    DEEP = "deep"
    REM = "rem"
    ASLEEP_UNSPECIFIED = "asleep_unspecified"
    OUT_OF_BED = "out_of_bed"
    UNKNOWN = "unknown"


class SleepStage(ContractModel):
    stage: SleepStageType
    source_label: SourceLabel | None = None
    interval: TimeInterval

    @model_validator(mode="after")
    def _bounded(self) -> Self:
        if self.interval.end is None:
            raise ValueError("sleep stage requires an end time")
        return self


class StageTotal(ContractModel):
    stage: SleepStageType
    duration: MeasuredValue = MISSING


class SleepSession(CanonicalRecord):
    RECORD_TYPE: ClassVar[str] = "sleep"
    CATEGORY: ClassVar[DataCategory] = DataCategory.SLEEP

    record_type: Literal["sleep"] = "sleep"
    is_nap: bool | None = None
    stages: tuple[SleepStage, ...] = Field(default=(), max_length=10_000)
    reported_total_sleep: MeasuredValue = MISSING
    reported_time_in_bed: MeasuredValue = MISSING
    reported_stage_totals: tuple[StageTotal, ...] = Field(default=(), max_length=16)

    @model_validator(mode="after")
    def _bounds(self) -> Self:
        if self.interval.end is None:
            raise ValueError("sleep session requires an end time")
        start, end = self.interval.start.utc, self.interval.end.utc
        for st in self.stages:
            assert st.interval.end is not None
            if st.interval.start.utc < start or st.interval.end.utc > end:
                raise ValueError("sleep stage outside session interval")
        return self

    CLASSIFICATION_RULES: ClassVar[tuple[tuple[str, Sensitivity], ...]] = (
        ("record_type", Sensitivity.OPERATIONAL),
        ("is_nap", Sensitivity.HEALTH),
        ("stages[].*", Sensitivity.HEALTH),
        ("reported_*", Sensitivity.HEALTH),
    )
