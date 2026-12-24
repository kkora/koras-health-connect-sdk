"""Canonical record envelope shared by every unified schema (HC-SDK-061..065, ADR-003).

``CanonicalRecord`` is the versioned envelope: schema version, record type, scoped record ID,
tenant/subject scope, provenance, observation interval, quality report and namespaced
provider-specific extensions.
"""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Annotated, ClassVar, Self

from pydantic import Field, StringConstraints, field_validator, model_validator

from koras_health_connect.abstractions.contracts import SCHEMA_VERSION, ContractModel, DataCategory, RecordScope
from koras_health_connect.models.provenance import Provenance
from koras_health_connect.models.values import MeasuredValue, TimeInterval
from koras_health_connect.privacy.classification import DEFAULT_CLASSIFIER, FieldClassifier, Sensitivity

SourceLabel = Annotated[str, StringConstraints(max_length=128)]


class QualitySeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class QualityIssue(ContractModel):
    """A structured validation finding. Carries a code and path, never the offending value."""

    code: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{2,63}$")]
    path: Annotated[str, StringConstraints(max_length=128)]
    severity: QualitySeverity


class QualityStatus(StrEnum):
    UNCHECKED = "unchecked"
    VALID = "valid"
    WARNING = "warning"  # usable, with warnings
    INVALID = "invalid"  # must not be treated as a trusted canonical record


class QualityReport(ContractModel):
    status: QualityStatus = QualityStatus.UNCHECKED
    issues: tuple[QualityIssue, ...] = Field(default=(), max_length=256)


class ScoreScale(ContractModel):
    """Scale of a source-specific score. Scores on different scales are never equated."""

    minimum: float | None = None
    maximum: float | None = None
    label: SourceLabel | None = None
    higher_is_better: bool | None = None

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.minimum is not None and self.maximum is not None and self.minimum >= self.maximum:
            raise ValueError("scale minimum must be below maximum")
        return self


class ProviderMetric(ContractModel):
    """Namespaced provider-specific value preserved with its original unit/method (HC-SDK-070)."""

    namespace: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,31}\.[a-z][a-z0-9_.]{1,63}$")]
    value: MeasuredValue | None = None
    text_value: Annotated[str, StringConstraints(max_length=256)] | None = None
    method: SourceLabel | None = None
    scale: ScoreScale | None = None
    schema_ref: Annotated[str, StringConstraints(max_length=128)] | None = None

    @model_validator(mode="after")
    def _has_value(self) -> Self:
        if self.value is None and self.text_value is None:
            raise ValueError("provider metric needs a value or text_value")
        return self


class CanonicalRecord(ContractModel):
    """Versioned envelope common to all canonical record types."""

    RECORD_TYPE: ClassVar[str] = "record"
    CATEGORY: ClassVar[DataCategory]
    CLASSIFICATION_RULES: ClassVar[tuple[tuple[str, Sensitivity], ...]] = ()

    schema_version: Annotated[str, StringConstraints(pattern=r"^1\.\d+\.\d+$")] = SCHEMA_VERSION
    record_id: str
    scope: RecordScope
    provenance: Provenance
    interval: TimeInterval
    quality: QualityReport = Field(default_factory=QualityReport)
    extensions: tuple[ProviderMetric, ...] = Field(default=(), max_length=64)

    @property
    def required_categories(self) -> frozenset[DataCategory]:
        """Every data category this instance contains; consent/policy must cover all of them."""
        cats = {self.CATEGORY}
        if self.extensions:
            cats.add(DataCategory.PROVIDER_EXTENSION)
        return frozenset(cats)

    @field_validator("record_id")
    @classmethod
    def _uuid(cls, v: str) -> str:
        try:
            uuid.UUID(v)
        except ValueError as exc:
            raise ValueError("record_id must be a UUID (use scoped_record_id)") from exc
        return v

    @model_validator(mode="after")
    def _unique_extensions(self) -> Self:
        names = [e.namespace for e in self.extensions]
        if len(names) != len(set(names)):
            raise ValueError("duplicate provider metric namespace")
        return self


#: Classification rules shared by every record type (envelope fields).
ENVELOPE_RULES: tuple[tuple[str, Sensitivity], ...] = (
    ("interval.*", Sensitivity.HEALTH),
    ("provenance.*", Sensitivity.OPERATIONAL),
    ("quality.*", Sensitivity.OPERATIONAL),
)


def missing() -> MeasuredValue:
    return MeasuredValue.missing()


#: Shared immutable default for measurement fields that the source did not report.
MISSING = MeasuredValue.missing()


def classifier_for(record_cls: type[CanonicalRecord]) -> FieldClassifier:
    """Classifier with the envelope and record-type rules applied (HC-SDK-073)."""
    return DEFAULT_CLASSIFIER.with_rules(record_cls.RECORD_TYPE, (*ENVELOPE_RULES, *record_cls.CLASSIFICATION_RULES))
