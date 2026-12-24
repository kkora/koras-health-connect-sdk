"""Value types shared by all canonical schemas.

- ``MeasuredValue`` (HC-SDK-066): canonical value + unit, original value + unit, explicit status.
- ``Instant`` and ``TimeInterval`` (HC-SDK-067): UTC with original offset/zone and zone status.
"""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, StringConstraints, field_validator, model_validator

from koras_health_connect.abstractions.contracts import ContractModel


class ValueStatus(StrEnum):
    PRESENT = "present"
    MISSING = "missing"  # source did not report a value
    INVALID = "invalid"  # source reported a value that failed validation
    NOT_SUPPORTED = "not_supported"  # source/format cannot provide this metric
    WITHHELD = "withheld"  # value exists but was removed by policy for this destination


class MeasuredValue(ContractModel):
    """A measurement with explicit presence state. Missing is never represented as zero."""

    status: ValueStatus = ValueStatus.PRESENT
    value: float | None = None
    unit: str | None = None
    original_value: float | None = None
    original_unit: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.status is ValueStatus.PRESENT:
            if self.value is None or self.unit is None:
                raise ValueError("present values require value and unit")
            if not math.isfinite(self.value):
                raise ValueError("value must be finite")
        elif self.value is not None:
            raise ValueError("non-present values must not carry a canonical value")
        return self

    @classmethod
    def missing(cls) -> MeasuredValue:
        return cls(status=ValueStatus.MISSING)

    @classmethod
    def not_supported(cls) -> MeasuredValue:
        return cls(status=ValueStatus.NOT_SUPPORTED)

    @classmethod
    def invalid(cls, original_value: float | None = None, original_unit: str | None = None) -> MeasuredValue:
        ov = original_value if original_value is not None and math.isfinite(original_value) else None
        return cls(status=ValueStatus.INVALID, original_value=ov, original_unit=original_unit)

    @property
    def is_present(self) -> bool:
        return self.status is ValueStatus.PRESENT

    @property
    def carries_data(self) -> bool:
        """True if any value (canonical or original, valid or not) is carried. Used for consent scoping."""
        return self.value is not None or self.original_value is not None


def measure(value: float | None, unit: str) -> MeasuredValue:
    """Build a canonical ``MeasuredValue`` from a source value and unit (None → MISSING)."""
    from koras_health_connect.normalization.units import resolve_unit, to_canonical

    if value is None:
        return MeasuredValue.missing()
    canonical, cunit = to_canonical(value, unit)
    return MeasuredValue(value=canonical, unit=cunit, original_value=value, original_unit=resolve_unit(unit))


#: Supported instant range; keeps datetime arithmetic far from overflow.
MIN_INSTANT = datetime(1900, 1, 1, tzinfo=UTC)
MAX_INSTANT = datetime(2200, 1, 1, tzinfo=UTC)


class ZoneStatus(StrEnum):
    KNOWN_ZONE = "known_zone"  # IANA zone known
    OFFSET_ONLY = "offset_only"  # fixed UTC offset known, zone unknown
    UTC_REPORTED = "utc_reported"  # source reported UTC explicitly; local zone unknown
    UNKNOWN = "unknown"  # naive local time with no zone information


class Instant(ContractModel):
    """A point in time normalized to UTC with original zone metadata (HC-SDK-067).

    When ``zone_status`` is UNKNOWN the source supplied a naive local time; ``utc`` then holds
    that wall-clock reading *labelled* UTC and ``utc_is_assumed`` is True. Consumers must not
    treat such instants as precise absolute times.
    """

    utc: datetime
    zone_status: ZoneStatus
    original_offset_minutes: int | None = Field(default=None, ge=-18 * 60, le=18 * 60)
    original_zone: Annotated[str, StringConstraints(max_length=64)] | None = None
    local_date: date | None = None
    utc_is_assumed: bool = False

    @field_validator("utc")
    @classmethod
    def _utc(cls, v: datetime) -> datetime:
        if v.tzinfo is None or v.utcoffset() != timedelta(0):
            raise ValueError("utc must be timezone-aware UTC")
        v = v.astimezone(UTC)
        if not MIN_INSTANT <= v <= MAX_INSTANT:
            raise ValueError("instant outside supported range (1900-2200)")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.zone_status is ZoneStatus.KNOWN_ZONE and not self.original_zone:
            raise ValueError("known_zone requires original_zone")
        if self.zone_status is ZoneStatus.OFFSET_ONLY and self.original_offset_minutes is None:
            raise ValueError("offset_only requires original_offset_minutes")
        if self.zone_status is ZoneStatus.UNKNOWN and not self.utc_is_assumed:
            raise ValueError("unknown zone instants must set utc_is_assumed")
        return self

    def sort_key(self) -> tuple[datetime, int]:
        """Deterministic ordering: by UTC, assumed instants after exact ones at the same time."""
        return (self.utc, 1 if self.utc_is_assumed else 0)


class TimeInterval(ContractModel):
    start: Instant
    end: Instant | None = None

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.end is not None and self.end.utc < self.start.utc:
            raise ValueError("interval end precedes start")
        return self

    @property
    def duration_seconds(self) -> float | None:
        return None if self.end is None else (self.end.utc - self.start.utc).total_seconds()
