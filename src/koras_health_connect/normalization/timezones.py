"""Time zone normalization (HC-SDK-067).

Rules (ADR-004):
- Aware datetimes are converted to UTC; the original offset is kept.
- Naive local times with an IANA zone are resolved with explicit DST handling: ambiguous
  (fold) and non-existent (gap) local times raise ``AmbiguousTimeError`` unless the caller
  passes an explicit ``DstResolution``.
- Naive times without zone are never assigned a guessed zone; they are marked UNKNOWN.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from enum import StrEnum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from koras_health_connect.core.errors import AmbiguousTimeError, ContractValidationError
from koras_health_connect.models.values import Instant, ZoneStatus


class DstResolution(StrEnum):
    REJECT = "reject"
    EARLIER = "earlier"  # fold=0
    LATER = "later"  # fold=1


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ContractValidationError("Unknown time zone.", details={"zone": name[:64]}) from exc


def _safe[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """Translate overflow/range errors from datetime arithmetic into HC-VAL-001 (non-retryable)."""

    @functools.wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return fn(*args, **kwargs)
        except (OverflowError, ValueError, OSError) as exc:
            if isinstance(exc, ContractValidationError):
                raise
            raise ContractValidationError("Timestamp out of supported range.") from exc

    return wrapper


def _offset_minutes(dt: datetime) -> int:
    off = dt.utcoffset()
    assert off is not None
    return int(off.total_seconds() // 60)


@_safe
def from_aware(dt: datetime, *, zone: str | None = None) -> Instant:
    """Normalize an aware datetime. ``zone`` records the IANA zone if the source supplied it."""
    if dt.tzinfo is None:
        raise ContractValidationError("Datetime must be timezone-aware.")
    offset = _offset_minutes(dt)
    utc = dt.astimezone(UTC)
    if zone:
        local = utc.astimezone(_zone(zone))
        return Instant(
            utc=utc,
            zone_status=ZoneStatus.KNOWN_ZONE,
            original_offset_minutes=_offset_minutes(local),
            original_zone=zone,
            local_date=local.date(),
        )
    if offset == 0 and (dt.tzinfo is UTC or dt.tzname() in ("UTC", "Z")):
        return Instant(utc=utc, zone_status=ZoneStatus.UTC_REPORTED, original_offset_minutes=0)
    return Instant(utc=utc, zone_status=ZoneStatus.OFFSET_ONLY, original_offset_minutes=offset, local_date=dt.date())


@_safe
def from_local(naive: datetime, zone: str, *, dst: DstResolution = DstResolution.REJECT) -> Instant:
    """Normalize a naive local wall-clock time in an IANA zone with explicit DST handling."""
    if naive.tzinfo is not None:
        raise ContractValidationError("Expected a naive local datetime.")
    tz = _zone(zone)
    early = naive.replace(tzinfo=tz, fold=0)
    late = naive.replace(tzinfo=tz, fold=1)
    exists = early.astimezone(UTC).astimezone(tz).replace(tzinfo=None) == naive
    ambiguous = early.utcoffset() != late.utcoffset()
    if ambiguous or not exists:
        if dst is DstResolution.REJECT:
            raise AmbiguousTimeError(details={"kind": "fold" if exists else "gap"})
        chosen = early if dst is DstResolution.EARLIER else late
    else:
        chosen = early
    return Instant(
        utc=chosen.astimezone(UTC),
        zone_status=ZoneStatus.KNOWN_ZONE,
        original_offset_minutes=_offset_minutes(chosen),
        original_zone=zone,
        local_date=naive.date(),
    )


@_safe
def from_naive_unknown(naive: datetime) -> Instant:
    """Keep a naive time with unknown zone; never guess a zone."""
    if naive.tzinfo is not None:
        raise ContractValidationError("Expected a naive datetime.")
    return Instant(
        utc=naive.replace(tzinfo=UTC), zone_status=ZoneStatus.UNKNOWN, local_date=naive.date(), utc_is_assumed=True
    )


@_safe
def parse_timestamp(text: str, *, zone: str | None = None, dst: DstResolution = DstResolution.REJECT) -> Instant:
    """Parse ISO-8601 text. ``Z``/offset → aware; naive + zone → local; naive alone → UNKNOWN."""
    raw = text.strip()
    if len(raw) > 64:
        raise ContractValidationError("Timestamp too long.")
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00") if raw.endswith("Z") else raw)
    except ValueError as exc:
        raise ContractValidationError("Invalid timestamp.") from exc
    if dt.tzinfo is not None:
        if raw.endswith("Z") and zone is None:
            return Instant(utc=dt.astimezone(UTC), zone_status=ZoneStatus.UTC_REPORTED, original_offset_minutes=0)
        return from_aware(dt, zone=zone)
    if zone:
        return from_local(dt, zone, dst=dst)
    return from_naive_unknown(dt)


@_safe
def from_epoch(seconds: float, *, offset_minutes: int | None = None) -> Instant:
    if not math.isfinite(seconds) or not (-62_135_596_800 <= seconds <= 253_402_300_799):
        raise ContractValidationError("Epoch seconds out of range.")
    if offset_minutes is not None and not (-18 * 60 <= offset_minutes <= 18 * 60):
        raise ContractValidationError("UTC offset out of range.")
    utc = datetime.fromtimestamp(seconds, tz=UTC)
    if offset_minutes is None:
        return Instant(utc=utc, zone_status=ZoneStatus.UTC_REPORTED, original_offset_minutes=0)
    local = utc.astimezone(_fixed(offset_minutes))
    return Instant(
        utc=utc, zone_status=ZoneStatus.OFFSET_ONLY, original_offset_minutes=offset_minutes, local_date=local.date()
    )


def _fixed(minutes: int) -> timezone:
    return timezone(timedelta(minutes=minutes))
