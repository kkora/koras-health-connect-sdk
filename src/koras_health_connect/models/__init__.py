"""Canonical data models (HC-SDK-061..065)."""

from typing import Annotated

from pydantic import Field, TypeAdapter

from koras_health_connect.models.activity import ActivityRecord, CadenceSemantic, SportType, SwimEnvironment
from koras_health_connect.models.base import (
    CanonicalRecord,
    ProviderMetric,
    QualityIssue,
    QualityReport,
    QualitySeverity,
    QualityStatus,
    ScoreScale,
)
from koras_health_connect.models.body import BodyMeasurement, BodyMetric
from koras_health_connect.models.performance import PerformanceKind, PerformanceRecord, TimingStatus
from koras_health_connect.models.provenance import Provenance, TransformationStep
from koras_health_connect.models.sleep import SleepSession, SleepStage, SleepStageType
from koras_health_connect.models.values import Instant, MeasuredValue, TimeInterval, ValueStatus, ZoneStatus, measure
from koras_health_connect.models.wellness import Aggregation, ObservationKind, WellnessMetric, WellnessObservation
from koras_health_connect.models.workout import (
    Lap,
    LapTrigger,
    Sample,
    StrengthSet,
    SwimLength,
    TrackPoint,
    WorkoutRecord,
)

AnyRecord = Annotated[
    ActivityRecord | WorkoutRecord | WellnessObservation | SleepSession | BodyMeasurement | PerformanceRecord,
    Field(discriminator="record_type"),
]
"""Discriminated union of every canonical record type."""

RECORD_ADAPTER: TypeAdapter[AnyRecord] = TypeAdapter(AnyRecord)
RECORD_TYPES: dict[str, type[CanonicalRecord]] = {
    cls.RECORD_TYPE: cls
    for cls in (ActivityRecord, WorkoutRecord, WellnessObservation, SleepSession, BodyMeasurement, PerformanceRecord)
}


def parse_record(data: object) -> CanonicalRecord:
    """Validate a JSON-compatible dict into the matching canonical record type."""
    return RECORD_ADAPTER.validate_python(data)


__all__ = [
    "RECORD_ADAPTER",
    "RECORD_TYPES",
    "ActivityRecord",
    "Aggregation",
    "AnyRecord",
    "BodyMeasurement",
    "BodyMetric",
    "CadenceSemantic",
    "CanonicalRecord",
    "Instant",
    "Lap",
    "LapTrigger",
    "MeasuredValue",
    "ObservationKind",
    "PerformanceKind",
    "PerformanceRecord",
    "Provenance",
    "ProviderMetric",
    "QualityIssue",
    "QualityReport",
    "QualitySeverity",
    "QualityStatus",
    "Sample",
    "ScoreScale",
    "SleepSession",
    "SleepStage",
    "SleepStageType",
    "SportType",
    "StrengthSet",
    "SwimEnvironment",
    "SwimLength",
    "TimeInterval",
    "TimingStatus",
    "TrackPoint",
    "TransformationStep",
    "ValueStatus",
    "WellnessMetric",
    "WellnessObservation",
    "WorkoutRecord",
    "ZoneStatus",
    "measure",
    "parse_record",
]
