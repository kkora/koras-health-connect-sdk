"""Synthetic canonical record builders for tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from koras_health_connect.abstractions.contracts import RecordScope
from koras_health_connect.models.provenance import Provenance
from koras_health_connect.models.values import Instant, TimeInterval, ZoneStatus
from koras_health_connect.privacy.isolation import scoped_record_id

T0 = datetime(2026, 6, 1, 6, 0, tzinfo=UTC)
SCOPE = RecordScope(tenant_id="tenant-a", subject_id="subject-1")


def instant(offset_s: float = 0) -> Instant:
    return Instant(utc=T0 + timedelta(seconds=offset_s), zone_status=ZoneStatus.UTC_REPORTED, original_offset_minutes=0)


def interval(start_s: float = 0, end_s: float | None = 3600) -> TimeInterval:
    return TimeInterval(start=instant(start_s), end=None if end_s is None else instant(end_s))


def prov(rid: str = "r-1", source: str = "synthetic") -> Provenance:
    return Provenance(
        source_id=source,
        source_namespace=source,
        source_record_id=rid,
        adapter_id=source,
        adapter_version="1.0",
        sdk_version="0.1.0",
        ingested_at=T0,
    )


def envelope(rid: str = "r-1", scope: RecordScope = SCOPE, source: str = "synthetic", **kw) -> dict:
    base = {
        "record_id": scoped_record_id(scope, source, rid),
        "scope": scope,
        "provenance": prov(rid, source),
        "interval": interval(),
    }
    base.update(kw)
    return base
