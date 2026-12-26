"""HC-SDK-003/004/010: Python side of the native bridge contract."""

import json
import uuid
from datetime import timedelta

import pytest

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.clock import FixedClock
from koras_health_connect.core.errors import (
    AuthorizationError,
    ConfigurationError,
    ContractValidationError,
    PolicyDeniedError,
)
from koras_health_connect.mobile import NativeHandoffReceiver, sign_envelope
from koras_health_connect.mobile.handoff import HandoffResult
from koras_health_connect.models import ActivityRecord, WellnessObservation
from koras_health_connect.privacy.consent import ConsentGrant
from koras_health_connect.privacy.source_policy import PolicyRegistry, SourcePolicy, SourceStatus, builtin_policies
from tests.support.factories import T0, ctx

KEY = b"h" * 32
ORIGIN = "com.example.synthetic.tracker"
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
    return sdk, NativeHandoffReceiver(sdk, KEY, allowed_origins=[ORIGIN])


def envelope(platform, hr, steps, run, **kw):
    base = {
        "handoff_version": "1.1",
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
                "source_origin": ORIGIN,
            },
            {
                "native_type": steps,
                "source_record_id": "s2",
                "start": "2026-05-31T00:00:00+02:00",
                "end": "2026-06-01T00:00:00+02:00",
                "value": 8200,
                "unit": "count",
                "source_origin": ORIGIN,
            },
            {
                "native_type": run,
                "source_record_id": "s3",
                "start": "2026-05-31T06:00:00+00:00",
                "end": "2026-05-31T06:30:00+00:00",
                "value": 5000,
                "unit": "m",
                "duration_seconds": 1800,
                "source_origin": ORIGIN,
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
        {
            "native_type": hr,
            "source_record_id": "y",
            "start": "2026-05-31T08:00:00+00:00",
            "value": 1,
            "unit": "kg",
            "source_origin": ORIGIN,
        },
    ]
    perms = [{"native_type": "VendorSecretType", "granted": True}, {"native_type": hr, "granted": True}]
    out = send(rx, source, envelope(platform, hr, steps, run, records=recs, permissions=perms))
    assert out.records == () and {i.code for i in out.issues} == {"TYPE_UNSUPPORTED", "RECORD_INVALID"}


def test_native_sources_never_bundle_vendor_binaries():
    from pathlib import Path

    root = Path(__file__).resolve().parents[3] / "mobile"
    # Local build output (never committed or packaged) holds compiled copies of our own code.
    generated = {"build", ".gradle", ".kotlin", ".build", ".swiftpm"}
    files = [p for p in root.rglob("*") if p.is_file() and not generated & set(p.relative_to(root).parts)]
    assert files and not any(p.suffix in (".aar", ".jar", ".so", ".framework", ".xcframework", ".a") for p in files)
    readme = (root / "README.md").read_text(encoding="utf-8")
    status = " ".join(readme.split())
    assert "has begun but **no real record has been read yet**. The Samsung bridge has **not been tested on a" in status
    assert "not bundled" in readme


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


# --- originating-app policy (ADR-015): a device health store is not a route around a provider hold ---
def _with_origin(platform, hr, origin):
    rec = {
        "native_type": hr,
        "source_record_id": "o1",
        "start": "2026-05-31T08:00:00+00:00",
        "value": 60,
        "unit": "bpm",
    }
    if origin is not None:
        rec["source_origin"] = origin
    return envelope(platform, hr, "x", "y", records=[rec], permissions=[{"native_type": hr, "granted": True}])


@pytest.mark.parametrize(("platform", "source", "hr", "steps", "run"), PLATFORMS)
@pytest.mark.parametrize(
    ("origin", "code"),
    [
        (None, "ORIGIN_MISSING"),
        ("  ", "ORIGIN_MISSING"),
        ("com.strava", "ORIGIN_POLICY_HOLD"),
        ("COM.STRAVA.stravaride", "ORIGIN_POLICY_HOLD"),
        ("com.ouraring.oura", "ORIGIN_POLICY_HOLD"),
        ("com.\uff53trava", "ORIGIN_POLICY_HOLD"),  # full-width s
        ("com.unknown.app", "ORIGIN_NOT_ALLOWED"),
        (ORIGIN + ".evil", "ORIGIN_NOT_ALLOWED"),
    ],
)
def test_held_unknown_and_missing_origins_are_refused(platform, source, hr, steps, run, origin, code):
    _, rx = env(source)
    out = send(rx, source, _with_origin(platform, hr, origin))
    assert out.records == () and [i.code for i in out.issues] == [code]
    assert not (origin or "").strip() or origin not in out.model_dump_json()


@pytest.mark.parametrize(("platform", "source", "hr", "steps", "run"), PLATFORMS)
def test_origin_allowlist_is_empty_by_default_and_origin_is_kept_in_lineage(platform, source, hr, steps, run):
    sdk, rx = env(source)
    default = NativeHandoffReceiver(sdk, KEY)
    assert send(default, source, _with_origin(platform, hr, ORIGIN)).issues[0].code == "ORIGIN_NOT_ALLOWED"
    (rec,) = send(rx, source, _with_origin(platform, hr, ORIGIN.upper())).records
    assert rec.provenance.lineage[0].note == f"origin:{ORIGIN}"  # one spelling, whatever was sent


@pytest.mark.feature("HC-SDK-002", "HC-SDK-007", "HC-SDK-074")
@pytest.mark.parametrize(
    "bad",
    [["com.strava"], ["com.ouraring.oura"], ["ok.app", "x.oura_v2"], [""], "com.example"]
    + [
        [o]
        for o in ("com.s.trava", "com.mystrava", "o-ura", "com.\u0455trava", "com.str\u200bava", "com.a\n", " com.a")
    ],
)
def test_held_origins_can_never_be_allowlisted(bad):
    sdk, _ = env("android_health_connect")
    with pytest.raises(ConfigurationError):
        NativeHandoffReceiver(sdk, KEY, allowed_origins=bad)


@pytest.mark.feature("HC-SDK-004")
def test_version_1_0_envelopes_parse_but_their_originless_records_fail_closed():
    platform, source, hr, _steps, _run = HR_ONLY.values
    _, rx = env(source)
    body = json.loads(_with_origin(platform, hr, None)) | {"handoff_version": "1.0"}
    out = send(rx, source, json.dumps(body).encode())
    assert out.records == () and out.issues[0].code == "ORIGIN_MISSING"


@pytest.mark.parametrize(
    ("platform", "source", "native_type", "unit", "value", "metric", "method"),
    [
        pytest.param(*case, marks=pytest.mark.feature(fid))
        for fid, case in [
            (
                "HC-SDK-003",
                (
                    "ios_healthkit",
                    "apple_healthkit",
                    "HKQuantityTypeIdentifierHeartRateVariabilitySDNN",
                    "hrv_ms",
                    48.5,
                    "hrv",
                    "sdnn",
                ),
            ),
            (
                "HC-SDK-003",
                (
                    "ios_healthkit",
                    "apple_healthkit",
                    "HKQuantityTypeIdentifierVO2Max",
                    "mL/kg/min",
                    47.2,
                    "vo2_max",
                    None,
                ),
            ),
            (
                "HC-SDK-004",
                (
                    "android_health_connect",
                    "android_health_connect",
                    "HeartRateVariabilityRmssdRecord",
                    "hrv_ms",
                    41.0,
                    "hrv",
                    "rmssd",
                ),
            ),
            (
                "HC-SDK-004",
                (
                    "android_health_connect",
                    "android_health_connect",
                    "Vo2MaxRecord",
                    "mL/kg/min",
                    45.0,
                    "vo2_max",
                    None,
                ),
            ),
        ]
    ],
)
def test_hrv_method_is_fixed_by_platform_type_and_vo2_method_stays_unknown(
    platform, source, native_type, unit, value, metric, method
):
    _, rx = env(source)
    rec = {
        "native_type": native_type,
        "source_record_id": "m1",
        "start": "2026-05-31T08:00:00+00:00",
        "value": value,
        "unit": unit,
        "source_origin": ORIGIN,
    }
    payload = envelope(
        platform, "a", "b", "c", records=[rec], permissions=[{"native_type": native_type, "granted": True}]
    )
    (out,) = send(rx, source, payload).records
    assert (out.metric.value, out.value.value, out.method) == (metric, value, method)


@pytest.mark.feature("HC-SDK-003", "HC-SDK-004")
def test_active_energy_needs_its_own_consent_category():
    platform, source, *_ = HR_ONLY.values
    _, rx = env(source)  # policy and grant cover heart rate, wellness and activity, not energy
    rec = {
        "native_type": "ActiveCaloriesBurnedRecord",
        "source_record_id": "e1",
        "start": "2026-05-31T08:00:00+00:00",
        "end": "2026-05-31T09:00:00+00:00",
        "value": 210.0,
        "unit": "kcal",
        "source_origin": ORIGIN,
    }
    perms = [{"native_type": "ActiveCaloriesBurnedRecord", "granted": True}]
    with pytest.raises(PolicyDeniedError):
        send(rx, source, envelope(platform, "a", "b", "c", records=[rec], permissions=perms))


@pytest.mark.feature("HC-SDK-003", "HC-SDK-004", "HC-SDK-010")
def test_tampered_oversized_and_non_finite_payloads_are_rejected():
    platform, source, hr, _steps, _run = HR_ONLY.values
    _, rx = env(source)
    good = _with_origin(platform, hr, ORIGIN)
    with pytest.raises(AuthorizationError):  # one digit changed after signing
        rx.receive(ctx(source=source), good.replace(b'"value": 60', b'"value": 61'), sign_envelope(good, KEY))
    with pytest.raises(ContractValidationError):
        send(rx, source, b" " * (NativeHandoffReceiver.MAX_BYTES + 1))
    for constant in (b"NaN", b"Infinity"):
        out = send(rx, source, _with_origin(platform, hr, ORIGIN).replace(b'"value": 60', b'"value": ' + constant))
        assert out.records == () and out.issues[0].code == "RECORD_INVALID"


@pytest.mark.feature("HC-SDK-003", "HC-SDK-074")
def test_apple_devices_stay_apart_and_their_identifiers_are_refused():
    sdk, _ = env("apple_healthkit")
    platform, _, hr = PLATFORMS[0].values[:3]
    family = "com.apple.health.source"
    first, second = f"{family}-0123456789abcdef", f"{family}-fedcba9876543210"
    devices = NativeHandoffReceiver(sdk, KEY, allowed_origins=[family, ORIGIN])
    one = NativeHandoffReceiver(sdk, KEY, allowed_origins=[first])
    health_app = NativeHandoffReceiver(sdk, KEY, allowed_origins=["com.apple.Health"])

    def sent(rx, origin):
        out = send(rx, "apple_healthkit", _with_origin(platform, hr, origin))
        assert out.records or out.issues[0].code == "ORIGIN_NOT_ALLOWED"
        return [r.provenance.lineage[0].note for r in out.records]

    assert sent(devices, first) == [f"origin:{first}"] and sent(devices, second) == [f"origin:{second}"]
    assert sent(one, first) == [f"origin:{first}"] and sent(one, second) == []
    # Typed-in values and measurements are different sources: allowing one does not admit the other.
    assert sent(health_app, "com.apple.Health") == ["origin:com.apple.health"]
    assert sent(health_app, first) == [] and sent(devices, "com.apple.Health") == []
    uuid = "com.apple.health.00000000-0000-4000-8000-000000000001"
    for odd in (uuid, family, first + "0", first[:-1], family + "x", family + "-0123456789abcdeg", first + ".x"):
        assert sent(devices, odd) == [] and sent(health_app, odd) == [], odd
    for odd in (ORIGIN + "\n", "\t" + ORIGIN, ORIGIN.replace("k", "\u212a")):
        assert sent(devices, odd) == []
    with pytest.raises(ConfigurationError):  # a device identifier does not belong in a configuration either
        NativeHandoffReceiver(sdk, KEY, allowed_origins=[uuid])


@pytest.mark.feature("HC-SDK-003", "HC-SDK-004", "HC-SDK-010", "HC-SDK-074")
@pytest.mark.parametrize("platform,source,hr,steps,run", PLATFORMS)
def test_refused_input_never_reaches_tracebacks_or_logs(platform, source, hr, steps, run, caplog, capfd):
    import traceback

    _, rx = env(source)
    caplog.set_level("DEBUG")
    assert send(rx, source, _with_origin(platform, hr, "com.strava")).records == ()
    record = {"native_type": hr, "source_record_id": "r", "value": "7777", "source_origin": "com.strava", "zz": 1}
    with pytest.raises(ContractValidationError) as err:
        send(rx, source, envelope(platform, hr, steps, run, records=[record]))
    seen = "".join(traceback.format_exception(err.value)) + caplog.text + "".join(capfd.readouterr())
    assert "strava" not in seen and "7777" not in seen


@pytest.mark.feature("HC-SDK-004")
def test_odd_signatures_and_deep_nesting_raise_typed_errors():
    _, rx = env("android_health_connect")
    for signature in ("\xe9", "\ud800", ""):
        with pytest.raises(AuthorizationError):
            rx.receive(ctx(source="android_health_connect"), b"{}", signature)
    deep = b"[" * 200_000
    with pytest.raises(ContractValidationError):
        rx.receive(ctx(source="android_health_connect"), deep, sign_envelope(deep, KEY))


@pytest.mark.feature("HC-SDK-004", "HC-SDK-074")
def test_native_phone_records_need_the_phone_label_and_lose_their_identifier():
    sdk, default = env("android_health_connect")
    platform, _, hr = PLATFORMS[1].values[:3]
    phone = "com.android.healthconnect.phone"
    chosen = NativeHandoffReceiver(sdk, KEY, allowed_origins=[phone])
    for sent in (phone, phone + ".synthetic0000"):  # the bridge sends the label; the longer form is a second line
        refused = send(default, "android_health_connect", _with_origin(platform, hr, sent))
        assert refused.records == () and refused.issues[0].code == "ORIGIN_NOT_ALLOWED"
        (rec,) = send(chosen, "android_health_connect", _with_origin(platform, hr, sent)).records
        assert rec.provenance.lineage[0].note == f"origin:{phone}"
    for other in ("android", phone + "x"):
        assert send(chosen, "android_health_connect", _with_origin(platform, hr, other)).records == ()


@pytest.mark.feature("HC-SDK-004", "HC-SDK-074", "HC-SDK-079")
def test_a_deletion_notice_covers_only_the_same_connection():
    sdk, rx = env("android_health_connect")
    platform, _, hr, steps, run = PLATFORMS[1].values
    stored = send(rx, "android_health_connect", envelope(platform, hr, steps, run)).records[0]

    def at(record_id, **changes):
        provenance = stored.provenance.model_copy(
            update={
                "source_record_id": f"{platform}:{record_id}",
                "source_id": changes.pop("source_id", "android_health_connect"),
            }
        )
        return stored.model_copy(update={"provenance": provenance, **changes})

    payload = envelope(platform, hr, steps, run, records=[], deleted_record_ids=["a1"])
    out = send(rx, "android_health_connect", payload)
    assert out.deletes(at("a1")) and out.deletes(at("a1/0")) and out.deletes(at("a1/12"))
    assert not out.deletes(at("a10")) and not out.deletes(at("b1")) and not out.deletes(at("x/a1"))
    assert not out.deletes(at("a1", source_id="samsung_health"))
    for field in ("tenant_id", "subject_id"):
        assert not out.deletes(at("a1", scope=stored.scope.model_copy(update={field: "someone-else"})))
    assert not HandoffResult(platform=platform, deleted_source_record_ids=out.deleted_source_record_ids).deletes(
        at("a1")
    )
