"""HC-SDK-003/004/010: Python side of the native bridge contract (native code is not built here)."""

import json
import uuid
from datetime import timedelta

import pytest

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.clock import FixedClock
from koras_health_connect.core.errors import AuthorizationError, ContractValidationError, PolicyDeniedError
from koras_health_connect.mobile import NativeHandoffReceiver, sign_envelope
from koras_health_connect.models import ActivityRecord, WellnessObservation
from koras_health_connect.privacy.consent import ConsentGrant
from koras_health_connect.privacy.source_policy import PolicyRegistry, SourcePolicy, SourceStatus, builtin_policies
from tests.support.factories import T0, ctx

KEY = b"h" * 32
VERIFIERS = {}


def sdk_verifier(sdk):
    return VERIFIERS[id(sdk)]


PLATFORMS = [
    pytest.param(
        "ios_healthkit",
        "apple_healthkit",
        "HKQuantityTypeIdentifierHeartRate",
        "HKQuantityTypeIdentifierStepCount",
        "HKWorkoutTypeIdentifier.running",
        marks=pytest.mark.feature("HC-SDK-003"),
        id="HC-SDK-003",
    ),
    pytest.param(
        "android_health_connect",
        "android_health_connect",
        "HeartRateRecord",
        "StepsRecord",
        "ExerciseSessionRecord.running",
        marks=pytest.mark.feature("HC-SDK-004"),
        id="HC-SDK-004",
    ),
    pytest.param(
        "samsung_health",
        "samsung_health",
        "heart_rate",
        "steps",
        "exercise.running",
        marks=pytest.mark.feature("HC-SDK-010"),
        id="HC-SDK-010",
    ),
]


def env(source, approved=True, consent=True):
    reg_policies = [p for p in builtin_policies() if p.source_id != source]
    if approved:  # stands in for a future owner-recorded platform approval (test-only evidence)
        reg_policies.append(
            SourcePolicy(
                source_id=source,
                policy_version="native-test",
                status=SourceStatus.APPROVED,
                approval_evidence_ref="synthetic-native-test",
                allowed_categories={DataCategory.HEART_RATE, DataCategory.WELLNESS, DataCategory.ACTIVITY},
                allowed_purposes={Purpose.SYNC},
                allowed_destinations={Destination.CONSUMER_STORAGE},
            )
        )
    else:
        reg_policies.append(next(p for p in builtin_policies() if p.source_id == source))
    sdk, verifier = HealthConnect.synthetic(clock=FixedClock(T0), policies=PolicyRegistry(reg_policies))
    VERIFIERS[id(sdk)] = verifier
    if consent:
        sdk.consent_store.put(
            verifier.sign(
                ConsentGrant(
                    grant_id="native-grant",
                    version=1,
                    tenant_id="tenant-a",
                    subject_id="subject-1",
                    source_id=source,
                    categories=frozenset({DataCategory.HEART_RATE, DataCategory.WELLNESS, DataCategory.ACTIVITY}),
                    purposes=frozenset({Purpose.SYNC}),
                    destinations=frozenset({Destination.CONSUMER_STORAGE}),
                    issued_at=T0 - timedelta(days=1),
                    expires_at=T0 + timedelta(days=1),
                    issuer="synthetic-issuer",
                )
            )
        )
    return sdk, NativeHandoffReceiver(sdk, KEY)


def envelope(platform, hr, steps, run, **kw):
    base = {
        "handoff_version": "1.0",
        "envelope_id": uuid.uuid4().hex,
        "platform": platform,
        "tenant_id": "tenant-a",
        "subject_id": "subject-1",
        "consent_grant_id": "native-grant",
        "created_at": T0.isoformat(),
        "device_supported": True,
        "bridge_version": "0.1.0",
        "permissions": [
            {"native_type": hr, "granted": True},
            {"native_type": steps, "granted": True},
            {"native_type": run, "granted": True},
        ],
        "records": [
            {
                "native_type": hr,
                "source_record_id": "s1",
                "start": "2026-05-31T08:00:00+00:00",
                "value": 62,
                "unit": "bpm",
            },
            {
                "native_type": steps,
                "source_record_id": "s2",
                "start": "2026-05-31T00:00:00+02:00",
                "end": "2026-06-01T00:00:00+02:00",
                "value": 8200,
                "unit": "count",
            },
            {
                "native_type": run,
                "source_record_id": "s3",
                "start": "2026-05-31T06:00:00+00:00",
                "end": "2026-05-31T06:30:00+00:00",
                "value": 5000,
                "unit": "m",
                "duration_seconds": 1800,
            },
        ],
    }
    base.update(kw)
    return json.dumps(base).encode()


def send(receiver, source, payload, key=KEY):
    return receiver.receive(ctx(source=source), payload, sign_envelope(payload, key))


@pytest.mark.parametrize(("platform", "source", "hr", "steps", "run"), PLATFORMS)
def test_authorized_records_map_with_source_time_and_provenance(platform, source, hr, steps, run):
    sdk, rx = env(source)
    out = send(rx, source, envelope(platform, hr, steps, run))
    kinds = {type(r) for r in out.records}
    assert kinds == {WellnessObservation, ActivityRecord} and out.issues == ()
    steps_rec = next(r for r in out.records if isinstance(r, WellnessObservation) and r.metric.value == "steps")
    assert (
        steps_rec.interval.start.original_offset_minutes == 120
        and steps_rec.provenance.consent_grant_id == "native-grant"
    )
    assert all(r.provenance.source_record_id.startswith(platform) for r in out.records)


@pytest.mark.parametrize(("platform", "source", "hr", "steps", "run"), PLATFORMS)
def test_unsupported_device_missing_or_revoked_permission_means_no_export(platform, source, hr, steps, run):
    sdk, rx = env(source)
    assert send(rx, source, envelope(platform, hr, steps, run, device_supported=False)).records == ()
    perms = [{"native_type": hr, "granted": False}, {"native_type": steps, "granted": True}]
    out = send(rx, source, envelope(platform, hr, steps, run, permissions=perms))
    assert {i.code for i in out.issues} == {"TYPE_NOT_AUTHORIZED"} and len(out.records) == 1


@pytest.mark.parametrize(("platform", "source", "hr", "steps", "run"), PLATFORMS)
def test_handoff_scoped_signed_and_consent_bound(platform, source, hr, steps, run):
    sdk, rx = env(source)
    payload = envelope(platform, hr, steps, run)
    with pytest.raises(AuthorizationError):
        send(rx, source, payload, key=b"x" * 32)
    with pytest.raises(AuthorizationError):
        rx.receive(ctx(source=source, subject="subject-2"), payload, sign_envelope(payload, KEY))
    with pytest.raises(AuthorizationError):
        send(rx, source, envelope(platform, hr, steps, run, consent_grant_id="other-grant"))
    with pytest.raises(ContractValidationError):
        send(rx, source, envelope(platform, hr, steps, run, handoff_version="9.9"))


@pytest.mark.parametrize(("platform", "source", "hr", "steps", "run"), PLATFORMS)
def test_sdk_baseline_keeps_native_sources_disabled(platform, source, hr, steps, run):
    _, rx = env(source, approved=False)
    with pytest.raises(PolicyDeniedError):
        send(rx, source, envelope(platform, hr, steps, run))
    _, rx2 = env(source, consent=False)
    with pytest.raises(PolicyDeniedError):
        send(rx2, source, envelope(platform, hr, steps, run))


@pytest.mark.parametrize(("platform", "source", "hr", "steps", "run"), PLATFORMS)
def test_deletions_change_token_expiry_and_paging_reported(platform, source, hr, steps, run):
    _, rx = env(source)
    out = send(
        rx,
        source,
        envelope(platform, hr, steps, run, deleted_record_ids=["s9"], change_token_expired=True, next_page_token="p2"),
    )
    assert out.deleted_source_record_ids == (f"{platform}:s9",) and out.resync_required and out.next_page_token == "p2"
    assert "CHANGE_TOKEN_EXPIRED" in {i.code for i in out.issues}


@pytest.mark.parametrize(("platform", "source", "hr", "steps", "run"), PLATFORMS)
def test_unknown_types_and_wrong_units_rejected_per_record(platform, source, hr, steps, run):
    _, rx = env(source)
    recs = [
        {"native_type": "VendorSecretType", "source_record_id": "x", "start": "2026-05-31T08:00:00+00:00"},
        {"native_type": hr, "source_record_id": "y", "start": "2026-05-31T08:00:00+00:00", "value": 1, "unit": "kg"},
    ]
    perms = [{"native_type": "VendorSecretType", "granted": True}, {"native_type": hr, "granted": True}]
    out = send(rx, source, envelope(platform, hr, steps, run, records=recs, permissions=perms))
    assert out.records == () and {i.code for i in out.issues} == {"TYPE_UNSUPPORTED", "RECORD_INVALID"}


def test_native_sources_never_bundle_vendor_binaries():
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / "mobile"
    files = [p for p in root.rglob("*") if p.is_file()]
    assert files and not any(p.suffix in (".aar", ".jar", ".so", ".framework", ".xcframework", ".a") for p in files)
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert "not been compiled" in readme and "not bundled" in readme


# --- automated review regressions: freshness, replay, gating of non-record content, per-category grant ---
HR_ONLY = PLATFORMS[1]


def _hr_only(platform, hr, **kw):
    kw.setdefault("permissions", [{"native_type": hr, "granted": True}])
    return envelope(platform, hr, "x", "y", records=[], **kw)


@pytest.mark.feature("HC-SDK-004")
def test_replayed_stale_future_and_naive_envelopes_rejected():
    platform, source, hr, steps, run = HR_ONLY.values
    _, rx = env(source)
    payload = envelope(platform, hr, steps, run)
    send(rx, source, payload)
    with pytest.raises(AuthorizationError, match="HC-AUTH-003"):
        send(rx, source, payload)  # identical signed bytes
    for created in (T0 - timedelta(hours=1), T0 + timedelta(hours=1)):
        with pytest.raises(AuthorizationError):
            send(rx, source, envelope(platform, hr, steps, run, created_at=created.isoformat()))
    with pytest.raises(AuthorizationError):
        send(rx, source, envelope(platform, hr, steps, run, created_at="2026-06-01T00:00:00"))


@pytest.mark.feature("HC-SDK-004")
def test_deletion_only_envelopes_are_gated_by_policy_and_consent():
    platform, source, hr, _steps, _run = HR_ONLY.values
    extra = {"deleted_record_ids": ["s9"], "change_token_expired": True, "next_page_token": "p2"}
    _, disabled = env(source, approved=False)
    with pytest.raises(PolicyDeniedError):
        send(disabled, source, _hr_only(platform, hr, **extra))
    _, no_consent = env(source, consent=False)
    with pytest.raises(PolicyDeniedError):
        send(no_consent, source, _hr_only(platform, hr, **extra))
    _, rx = env(source)
    with pytest.raises(AuthorizationError):
        send(rx, source, _hr_only(platform, hr, consent_grant_id="someone-elses-grant", **extra))
    nothing = send(rx, source, _hr_only(platform, hr, permissions=[], **extra))
    assert nothing.deleted_source_record_ids == () and nothing.next_page_token is None
    assert not nothing.resync_required and "NOT_AUTHORIZED" in {i.code for i in nothing.issues}
    ok = send(rx, source, _hr_only(platform, hr, **extra))
    assert ok.deleted_source_record_ids == (f"{platform}:s9",) and ok.next_page_token == "p2"


@pytest.mark.feature("HC-SDK-004")
def test_envelope_grant_must_cover_every_category():
    platform, source, hr, steps, run = HR_ONLY.values
    sdk, rx = env(source)
    sdk.consent_store.put(  # a second, newer grant that covers heart rate only
        sdk_verifier(sdk).sign(
            ConsentGrant(
                grant_id="hr-grant",
                version=1,
                tenant_id="tenant-a",
                subject_id="subject-1",
                source_id=source,
                categories=frozenset({DataCategory.HEART_RATE}),
                purposes=frozenset({Purpose.SYNC}),
                destinations=frozenset({Destination.CONSUMER_STORAGE}),
                issued_at=T0 - timedelta(hours=1),
                expires_at=T0 + timedelta(days=1),
                issuer="synthetic-issuer",
            )
        )
    )
    with pytest.raises(AuthorizationError):  # native-grant does not authorize heart rate any more
        send(rx, source, envelope(platform, hr, steps, run))


@pytest.mark.feature("HC-SDK-004")
def test_deletions_alongside_records_are_authorized_against_all_granted_categories():
    platform, source, hr, steps, run = HR_ONLY.values
    sdk, rx = env(source)
    sdk.consent_store.put(  # newer grant: heart rate only, under the envelope's grant id
        sdk_verifier(sdk).sign(
            ConsentGrant(
                grant_id="native-grant",
                version=2,
                tenant_id="tenant-a",
                subject_id="subject-1",
                source_id=source,
                categories=frozenset({DataCategory.HEART_RATE}),
                purposes=frozenset({Purpose.SYNC}),
                destinations=frozenset({Destination.CONSUMER_STORAGE}),
                issued_at=T0 - timedelta(hours=1),
                expires_at=T0 + timedelta(days=1),
                issuer="synthetic-issuer",
            )
        )
    )
    hr_record = json.loads(envelope(platform, hr, steps, run))["records"][0]
    payload = envelope(platform, hr, steps, run, records=[hr_record], deleted_record_ids=["s9"])
    with pytest.raises(PolicyDeniedError):  # steps/activity are still granted on the device but not consented
        send(rx, source, payload)


@pytest.mark.feature("HC-SDK-004")
def test_full_replay_guard_refuses_instead_of_evicting():
    from koras_health_connect.core.errors import RateLimitedError
    from koras_health_connect.mobile.handoff import InMemoryReplayGuard

    guard = InMemoryReplayGuard(max_entries=1)
    assert guard.first_use("a", now=T0, horizon=T0 + timedelta(minutes=5))
    with pytest.raises(RateLimitedError):
        guard.first_use("b", now=T0, horizon=T0 + timedelta(minutes=5))
    assert not guard.first_use("a", now=T0, horizon=T0 + timedelta(minutes=5))
    assert guard.first_use("b", now=T0 + timedelta(minutes=6), horizon=T0 + timedelta(minutes=11))
