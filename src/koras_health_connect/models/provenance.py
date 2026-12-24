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
    lineage: tuple[TransformationStep, ...] = Field(default=(), max_length=64)

    @field_validator("ingested_at")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("ingested_at must be timezone-aware")
        return v.astimezone(UTC)

    def with_step(self, step: TransformationStep) -> Provenance:
        """Return a copy with ``step`` appended. Origin fields cannot be changed this way."""
        return self.model_copy(update={"lineage": (*self.lineage, step)})

    def with_decision(self, *, consent_grant_id: str | None, policy_version: str, decision_id: str) -> Provenance:
        if self.decision_id is not None and self.decision_id != decision_id:
            # Origin of authorization cannot be silently overwritten.
            raise ValueError("provenance already bound to a different decision")
        return self.model_copy(
            update={"consent_grant_id": consent_grant_id, "policy_version": policy_version, "decision_id": decision_id}
        )


def content_digest(payload: dict[str, Any]) -> str:
    """Stable SHA-256 digest over a JSON-compatible dict (key-sorted, compact)."""
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return "sha256:" + hashlib.sha256(blob.encode()).hexdigest()


def file_fingerprint(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()
