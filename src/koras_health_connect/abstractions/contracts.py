"""Typed public data and operation contracts (HC-SDK-085).

Every public contract is a frozen Pydantic model that rejects unknown fields. Contracts carry no
dependency on any hosted platform, database, web framework or AI protocol.
"""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Annotated, Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

#: Version of the canonical data contracts (independent of the package version, ADR-003).
SCHEMA_VERSION = "1.0.0"
#: Version of the provider adapter protocol (HC-SDK-083).
ADAPTER_CONTRACT_VERSION = "1.0"

ScopedId = Annotated[
    str,
    StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:@-]{0,127}$"),
]
"""Identifier safe for scoping: 1–128 chars, no whitespace or path separators."""

SourceId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_.-]{1,63}$")]
"""Lower-case source identifier such as ``synthetic`` or ``file.gpx``."""


class ContractModel(BaseModel):
    """Base for every public contract: immutable, strict about unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    def to_json_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dict (stable field names, no Python objects)."""
        return self.model_dump(mode="json", exclude_none=False)

    @classmethod
    def from_json_dict(cls, data: dict[str, Any]) -> Self:
        return cls.model_validate(data)

    def validated_copy(self, **update: Any) -> Self:
        """Copy with ``update`` applied and *all* validators re-run (unlike ``model_copy``)."""
        data = {name: getattr(self, name) for name in type(self).model_fields}
        data.update(update)
        return type(self).model_validate(data)


class Purpose(StrEnum):
    """Why data is being processed. Consent and source policy are evaluated per purpose."""

    SYNC = "sync"
    DISPLAY = "display"
    ANALYTICS = "analytics"
    EXPORT = "export"
    AI_DISCLOSURE = "ai_disclosure"
    SUPPORT = "support"
    DELETION = "deletion"


class Destination(StrEnum):
    """Where data is going after the SDK hands it over."""

    CONSUMER_STORAGE = "consumer_storage"
    USER_DISPLAY = "user_display"
    USER_EXPORT = "user_export"
    AI_ASSISTANT = "ai_assistant"
    THIRD_PARTY = "third_party"


class DataCategory(StrEnum):
    """Coarse data categories used by consent grants and source policies."""

    ACTIVITY = "activity"
    WORKOUT = "workout"
    HEART_RATE = "heart_rate"
    WELLNESS = "wellness"
    SLEEP = "sleep"
    BODY = "body"
    ENERGY = "energy"
    LOCATION = "location"
    NUTRITION = "nutrition"
    PROVIDER_EXTENSION = "provider_extension"
    CONNECTION = "connection"


class Operation(StrEnum):
    """Operations evaluated by the fail-closed policy engine (HC-SDK-082)."""

    READ = "read"
    NORMALIZE = "normalize"
    STORE = "store"
    DISPLAY = "display"
    EXPORT = "export"
    AI_DISCLOSE = "ai_disclose"
    DELETE = "delete"
    CONNECT = "connect"


class RecordScope(ContractModel):
    """Consumer-owned tenant/subject binding carried by every canonical record (HC-SDK-071)."""

    tenant_id: ScopedId
    subject_id: ScopedId


class RequestContext(ContractModel):
    """Explicit, consumer-authenticated context required for every SDK operation.

    The SDK never holds global user state; each call carries its own context.
    """

    tenant_id: ScopedId
    subject_id: ScopedId
    source_id: SourceId
    connection_id: ScopedId | None = None
    purpose: Purpose
    destination: Destination
    correlation_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{8,64}$")] = Field(
        default_factory=lambda: uuid.uuid4().hex
    )

    @property
    def scope(self) -> RecordScope:
        return RecordScope(tenant_id=self.tenant_id, subject_id=self.subject_id)

    def for_purpose(self, purpose: Purpose, destination: Destination) -> RequestContext:
        """Return a copy bound to a different purpose/destination (same identity)."""
        return self.model_copy(update={"purpose": purpose, "destination": destination})


class Page[T](ContractModel):
    """Generic bounded page of results with an opaque continuation."""

    items: tuple[T, ...]
    next_token: str | None = None


class OperationOutcome(StrEnum):
    SUCCESS = "success"
    PARTIAL = "partial"
    DENIED = "denied"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ExtensionPolicy(ContractModel):
    """Contract evolution rules exposed programmatically (see ADR-003)."""

    RULES: ClassVar[tuple[str, ...]] = (
        "Adding an optional field is a minor schema change.",
        "Removing or renaming a field, tightening a constraint or changing a canonical unit is a major change.",
        "Enumerations evolve through an explicit 'unknown' member plus the original source label.",
        "Unknown fields are rejected on input; consumers must not rely on extra keys.",
    )
