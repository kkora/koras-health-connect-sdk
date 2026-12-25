"""HC-SDK-003/004/010: envelopes written by the compiled Swift and Kotlin bridges are accepted unchanged.

The fixtures are real output of the native test suites (``python tooling/native_checks.py --update-golden``) from
synthetic samples. The Samsung fixture comes from the vendor-neutral bridge around a fake reader: it says nothing
about Samsung's own SDK.
"""

import hashlib
import hmac
from pathlib import Path

import pytest

from koras_health_connect.core.errors import AuthorizationError
from koras_health_connect.models import ActivityRecord
from tests.support.native_interop import EXPECTED_RECORDS, receive

GOLDEN = Path(__file__).resolve().parents[2] / "fixtures" / "native_handoff"
KEY = b"h" * 32
PLATFORMS = [
    pytest.param("ios_healthkit", marks=pytest.mark.feature("HC-SDK-003")),
    pytest.param("android_health_connect", marks=pytest.mark.feature("HC-SDK-004")),
    pytest.param("samsung_health", marks=pytest.mark.feature("HC-SDK-010")),
]


def golden(platform):
    return (GOLDEN / f"{platform}.json").read_bytes(), (GOLDEN / f"{platform}.sig").read_text(encoding="ascii")


def summary(platform):
    """The canonical content, without anything that legitimately differs between platforms."""
    result = receive(platform, *golden(platform), KEY)
    assert result.issues == () and len(result.records) == EXPECTED_RECORDS[platform]
    out = {}
    for rec in result.records:
        start = rec.interval.start
        assert (start.utc.isoformat(), start.original_offset_minutes) == ("2026-05-31T06:00:00+00:00", 120)
        if isinstance(rec, ActivityRecord):
            out[rec.sport.value] = (round(rec.distance.value, 3), rec.elapsed_time.value)
        else:
            out[rec.metric.value] = (round(rec.value.value, 3), rec.value.unit)
    return out


@pytest.mark.parametrize("platform", PLATFORMS)
def test_native_envelope_is_accepted_and_tampering_is_refused(platform):
    payload, signature = golden(platform)
    assert summary(platform)["heart_rate"] == (62.0, "bpm")
    for bad_payload, bad_signature, bad_key in (
        (payload.replace(b"62", b"63", 1), signature, KEY),
        (payload + b" ", signature, KEY),
        (payload, signature[::-1], KEY),
        (payload, signature, b"x" * 32),
    ):
        with pytest.raises(AuthorizationError):
            receive(platform, bad_payload, bad_signature, bad_key)


@pytest.mark.parametrize("platform", PLATFORMS)
def test_native_records_need_an_allowlisted_origin(platform):
    result = receive(platform, *golden(platform), KEY, origins=())
    assert result.records == () and {i.code for i in result.issues} == {"ORIGIN_NOT_ALLOWED"}


@pytest.mark.feature("HC-SDK-003", "HC-SDK-004", "HC-SDK-010")
def test_same_synthetic_measurements_give_the_same_canonical_values_on_every_platform():
    ios, android, samsung = (summary(p) for p in EXPECTED_RECORDS)
    assert ios == android
    assert samsung == {k: ios[k] for k in samsung} and set(samsung) == {"heart_rate", "steps", "running"}
    assert ios["running"] == (5000.0, 1800.0) and ios["active_energy"] == (210.0, "kcal")


@pytest.mark.feature("HC-SDK-003", "HC-SDK-004")
def test_signature_vector_shared_with_the_native_tests():
    digest = hmac.new(b"k" * 32, b"{}", hashlib.sha256).hexdigest()
    root = Path(__file__).resolve().parents[3] / "mobile"
    for test in (
        "ios/Tests/KorasHealthConnectBridgeTests/HandoffSignerTests.swift",
        "android/src/test/kotlin/com/koras/healthconnect/bridge/HandoffSignerTest.kt",
    ):
        assert digest in (root / test).read_text(encoding="utf-8")
