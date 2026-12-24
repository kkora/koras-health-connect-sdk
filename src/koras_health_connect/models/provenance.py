"""Data provenance and source tracking (HC-SDK-068).

Every canonical record carries a ``Provenance`` describing where it came from, how it was
transformed and under which consent/policy decision it was produced. Provenance is immutable;
transformations append lineage steps. A content digest lets consumers detect tampering. Raw
source payloads are not copied.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import Field, StringConstraints, field_validator

from koras_health_connect.abstractions.contracts import ContractModel, SourceId
from koras_health_connect.core.errors import IntegrityError, LimitExceededError

MAX_LINEAGE = 64
_Short = Annotated[str, StringConstraints(min_length=1, max_length=256)]


class TransformationStep(ContractModel):
    """One step in a record's lineage (parse, normalize, convert, filter, ...)."""

    step: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_.:-]{0,63}$")]
    component: Annotated[str, StringConstraints(max_length=128)]
    component_version: Annotated[str, StringConstraints(max_length=32)]
    note: Annotated[str, StringConstraints(max_length=256)] | None = None


class Provenance(ContractModel):
    source_id: SourceId
    source_namespace: _Short
    source_record_id: _Short
    source_record_version: Annotated[str, StringConstraints(max_length=64)] | None = None
    adapter_id: _Short
    adapter_version: Annotated[str, StringConstraints(max_length=32)]
    sdk_version: Annotated[str, StringConstraints(max_length=32)]
    ingested_at: datetime
    file_fingerprint: Annotated[str, StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$")] | None = None
    record_locator: Annotated[str, StringConstraints(max_length=128)] | None = None
    consent_grant_id: Annotated[str, StringConstraints(max_length=128)] | None = None
    policy_version: Annotated[str, StringConstraints(max_length=64)] | None = None
    decision_id: Annotated[str, StringConstraints(max_length=64)] | None = None
    lineage: tuple[TransformationStep, ...] = Field(default=(), max_length=MAX_LINEAGE)

    @field_validator("ingested_at")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("ingested_at must be timezone-aware")
        return v.astimezone(UTC)

    def with_step(self, step: TransformationStep) -> Provenance:
        """Return a validated copy with ``step`` appended. Origin fields are unchanged."""
        if len(self.lineage) >= MAX_LINEAGE:
            raise LimitExceededError("Lineage limit reached.", details={"max_lineage": MAX_LINEAGE})
        return self.validated_copy(lineage=(*self.lineage, step))

    def with_decision(self, *, consent_grant_id: str | None, policy_version: str, decision_id: str) -> Provenance:
        """Bind the authorizing decision. Only an exact idempotent rebind is allowed."""
        current = (self.consent_grant_id, self.policy_version, self.decision_id)
        new = (consent_grant_id, policy_version, decision_id)
        if any(v is not None for v in current) and current != new:
            raise IntegrityError("Provenance is already bound to a different decision.")
        return self.validated_copy(
            consent_grant_id=consent_grant_id, policy_version=policy_version, decision_id=decision_id
        )


def content_digest(payload: dict[str, Any]) -> str:
    """Stable SHA-256 digest over a JSON-compatible dict (key-sorted, compact)."""
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()


def file_fingerprint(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()
