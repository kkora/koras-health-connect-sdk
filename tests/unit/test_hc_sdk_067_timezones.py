from datetime import UTC, datetime, timedelta, timezone

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from koras_health_connect.core.errors import AmbiguousTimeError, ContractValidationError
from koras_health_connect.models.values import Instant, TimeInterval, ZoneStatus
from koras_health_connect.normalization.timezones import (
    DstResolution,
    from_aware,
    from_epoch,
    from_local,
    from_naive_unknown,
    parse_timestamp,
)

pytestmark = pytest.mark.feature("HC-SDK-067")


def test_offset_preserved_and_utc_normalized():
    i = parse_timestamp("2026-03-01T08:00:00+05:30")
    assert i.utc == datetime(2026, 3, 1, 2, 30, tzinfo=UTC)
    assert i.zone_status is ZoneStatus.OFFSET_ONLY and i.original_offset_minutes == 330


def test_z_suffix_is_utc_reported():
    i = parse_timestamp("2026-03-01T08:00:00Z")
    assert i.zone_status is ZoneStatus.UTC_REPORTED and i.original_offset_minutes == 0


def test_missing_zone_never_guessed():
    i = parse_timestamp("2026-03-01T08:00:00")
    assert i.zone_status is ZoneStatus.UNKNOWN and i.utc_is_assumed and i.original_zone is None


def test_dst_gap_rejected_unless_explicit():
    gap = datetime(2026, 3, 8, 2, 30)  # America/New_York spring forward
    with pytest.raises(AmbiguousTimeError):
        from_local(gap, "America/New_York")
    assert from_local(gap, "America/New_York", dst=DstResolution.EARLIER).zone_status is ZoneStatus.KNOWN_ZONE


def test_dst_fold_resolution_distinct():
    fold = datetime(2026, 11, 1, 1, 30)
    with pytest.raises(AmbiguousTimeError):
        from_local(fold, "America/New_York")
    early = from_local(fold, "America/New_York", dst=DstResolution.EARLIER)
    late = from_local(fold, "America/New_York", dst=DstResolution.LATER)
    assert late.utc - early.utc == timedelta(hours=1)
    assert (early.original_offset_minutes, late.original_offset_minutes) == (-240, -300)


def test_known_zone_round_trip_and_local_date():
    i = from_aware(datetime(2026, 1, 1, 23, 30, tzinfo=UTC), zone="Asia/Tokyo")
    assert i.local_date.isoformat() == "2026-01-02" and i.original_offset_minutes == 540
    assert Instant.model_validate(i.to_json_dict()) == i


@pytest.mark.parametrize("bad", ["not-a-time", "2026-13-01T00:00:00Z", "x" * 100])
def test_invalid_timestamps(bad):
    with pytest.raises(ContractValidationError):
        parse_timestamp(bad)


def test_unknown_zone_name_and_wrong_naivety():
    with pytest.raises(ContractValidationError):
        from_local(datetime(2026, 1, 1), "Mars/Olympus")
    with pytest.raises(ContractValidationError):
        from_aware(datetime(2026, 1, 1))
    with pytest.raises(ContractValidationError):
        from_naive_unknown(datetime(2026, 1, 1, tzinfo=UTC))


def test_instant_invariants():
    with pytest.raises(ValidationError):
        Instant(utc=datetime(2026, 1, 1), zone_status=ZoneStatus.UTC_REPORTED)
    with pytest.raises(ValidationError):
        Instant(utc=datetime(2026, 1, 1, tzinfo=UTC), zone_status=ZoneStatus.UNKNOWN)
    a = from_epoch(0)
    b = from_epoch(10, offset_minutes=-60)
    with pytest.raises(ValidationError):
        TimeInterval(start=b, end=a)
    assert TimeInterval(start=a, end=b).duration_seconds == 10


@given(
    st.datetimes(min_value=datetime(1990, 1, 1), max_value=datetime(2100, 1, 1)),
    st.integers(min_value=-14 * 60, max_value=14 * 60),
)
def test_ordering_deterministic_across_offsets(dt, offset):
    aware = dt.replace(tzinfo=timezone(timedelta(minutes=offset)))
    i = from_aware(aware)
    assert i.utc == aware.astimezone(UTC)
    assert i.sort_key() < (i.utc + timedelta(microseconds=1), 0)


@pytest.mark.parametrize(
    "call",
    [
        lambda: from_epoch(float("nan")),
        lambda: from_epoch(1e20),
        lambda: from_epoch(0, offset_minutes=10_000),
        lambda: from_aware(datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=5)))),
        lambda: parse_timestamp("9999-12-31T23:59:59-12:00"),
    ],
)
def test_out_of_range_inputs_raise_validation_errors(call):
    with pytest.raises(ContractValidationError):
        call()
