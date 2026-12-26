"""Native bridge handoff receiver (HC-SDK-003, HC-SDK-004, HC-SDK-010; ADR-011).

HealthKit, Health Connect and Samsung Health are on-device stores: data can only be read by a native
app on the user's device, after the user grants per-type permissions. The native bridge (``mobile/``)
packages authorized readings into a versioned ``NativeHandoffEnvelope``, signs it with a key provisioned
by the consumer, and hands it to the consumer backend, which passes it to this receiver.

The receiver:
- verifies the envelope signature (HMAC-SHA256, constant-time) and schema version;
- rejects stale, future-dated or timezone-naive envelopes and replays of an ``envelope_id``
  (in-memory guard by default; supply a durable ``HandoffReplayGuard`` for multi-process deployments);
- binds the envelope to the request context (tenant, subject, source, consent grant);
- refuses unsupported devices and any record whose type was not granted on the device, and treats a
  revoked platform permission as "no export";
- requires the SDK policy engine to allow storage (source policy + consent, checked per category against
  the envelope's consent grant) before returning *anything* actionable: records, deletion notices,
  resync flags or page tokens. Native sources are DISABLED in the SDK baseline until the owner records a
  platform approval;
- requires every record to name the app that originally wrote it (``source_origin``) and accepts only origins
  on the consumer's allowlist. Records written by a policy-held provider (Strava, Oura) are refused even if an
  allowlist entry would admit them: a device health store is not a route around a policy hold (ADR-015);
- maps a documented subset of native types to canonical records with provenance, and reports deletion
  notices and change-token expiry explicitly (no assumed history or background permission).

Series records (Health Connect ``HeartRateRecord``) arrive as one record per sample, with
``source_record_id`` = ``<record id>/<index>``. A deletion notice names the ``<record id>``, so a consumer must
also delete every stored ID that starts with ``<record id>/``. ``HandoffResult.deletes`` applies this rule.

The build and device-test state of the native bridges is recorded in ``mobile/README.md``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
from collections import OrderedDict
from collections.abc import Iterable
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated, Any, Protocol

from pydantic import Field, StringConstraints, ValidationError

from koras_health_connect._version import __version__
from koras_health_connect.abstractions.contracts import (
    ContractModel,
    DataCategory,
    Operation,
    RecordScope,
    RequestContext,
)
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.errors import (
    AuthorizationError,
    ConfigurationError,
    ContractValidationError,
    PolicyDeniedError,
    RateLimitedError,
)
from koras_health_connect.models import (
    Aggregation,
    CanonicalRecord,
    ObservationKind,
    Provenance,
    SportType,
    TimeInterval,
    WellnessMetric,
    WellnessObservation,
    measure,
)
from koras_health_connect.models.activity import ActivityRecord
from koras_health_connect.models.provenance import TransformationStep
from koras_health_connect.normalization.timezones import from_aware
from koras_health_connect.privacy.engine import denial_code
from koras_health_connect.privacy.isolation import scoped_record_id
from koras_health_connect.privacy.source_policy import canonical_origin, is_held_origin, origin_admitted

#: 1.1 added ``NativeRecord.source_origin``. 1.0 envelopes still parse, but their records name no origin and
#: are therefore refused one by one (ORIGIN_MISSING).
HANDOFF_VERSION = "1.1"
SUPPORTED_HANDOFF_VERSIONS = frozenset({"1.0", "1.1"})


class NativePlatform(StrEnum):
    IOS_HEALTHKIT = "ios_healthkit"
    ANDROID_HEALTH_CONNECT = "android_health_connect"
    SAMSUNG_HEALTH = "samsung_health"


SOURCE_FOR_PLATFORM = {
    NativePlatform.IOS_HEALTHKIT: "apple_healthkit",
    NativePlatform.ANDROID_HEALTH_CONNECT: "android_health_connect",
    NativePlatform.SAMSUNG_HEALTH: "samsung_health",
}

#: Documented native type identifiers → (canonical kind, metric/sport, category, expected unit).
#: HealthKit identifiers and Health Connect record class names are public platform type names.
TYPE_MAP: dict[NativePlatform, dict[str, tuple[str, str, DataCategory, str]]] = {
    NativePlatform.IOS_HEALTHKIT: {
        "HKQuantityTypeIdentifierHeartRate": ("wellness", "heart_rate", DataCategory.HEART_RATE, "bpm"),
        "HKQuantityTypeIdentifierRestingHeartRate": ("wellness", "resting_heart_rate", DataCategory.HEART_RATE, "bpm"),
        "HKQuantityTypeIdentifierStepCount": ("wellness", "steps", DataCategory.WELLNESS, "count"),
        "HKQuantityTypeIdentifierOxygenSaturation": ("wellness", "blood_oxygen", DataCategory.WELLNESS, "%"),
        "HKQuantityTypeIdentifierHeartRateVariabilitySDNN": ("wellness", "hrv", DataCategory.HEART_RATE, "hrv_ms"),
        "HKQuantityTypeIdentifierVO2Max": ("wellness", "vo2_max", DataCategory.WELLNESS, "mL/kg/min"),
        "HKQuantityTypeIdentifierActiveEnergyBurned": ("wellness", "active_energy", DataCategory.ENERGY, "kcal"),
        "HKWorkoutTypeIdentifier.running": ("activity", "running", DataCategory.ACTIVITY, "m"),
    },
    NativePlatform.ANDROID_HEALTH_CONNECT: {
        "HeartRateRecord": ("wellness", "heart_rate", DataCategory.HEART_RATE, "bpm"),
        "RestingHeartRateRecord": ("wellness", "resting_heart_rate", DataCategory.HEART_RATE, "bpm"),
        "StepsRecord": ("wellness", "steps", DataCategory.WELLNESS, "count"),
        "OxygenSaturationRecord": ("wellness", "blood_oxygen", DataCategory.WELLNESS, "%"),
        "HeartRateVariabilityRmssdRecord": ("wellness", "hrv", DataCategory.HEART_RATE, "hrv_ms"),
        "Vo2MaxRecord": ("wellness", "vo2_max", DataCategory.WELLNESS, "mL/kg/min"),
        "ActiveCaloriesBurnedRecord": ("wellness", "active_energy", DataCategory.ENERGY, "kcal"),
        "ExerciseSessionRecord.running": ("activity", "running", DataCategory.ACTIVITY, "m"),
    },
    NativePlatform.SAMSUNG_HEALTH: {
        "heart_rate": ("wellness", "heart_rate", DataCategory.HEART_RATE, "bpm"),
        "steps": ("wellness", "steps", DataCategory.WELLNESS, "count"),
        "exercise.running": ("activity", "running", DataCategory.ACTIVITY, "m"),
    },
}

#: Calculation methods fixed by the platform's own type definition (never inferred).
_METHOD = {
    "HKQuantityTypeIdentifierHeartRateVariabilitySDNN": "sdnn",
    "HeartRateVariabilityRmssdRecord": "rmssd",
}
_SUMMED = frozenset({WellnessMetric.STEPS, WellnessMetric.ACTIVE_ENERGY})

_Label = Annotated[str, StringConstraints(min_length=1, max_length=128)]


class PermissionGrant(ContractModel):
    native_type: _Label
    granted: bool


class NativeRecord(ContractModel):
    native_type: _Label
    source_record_id: _Label
    source_version: Annotated[str, StringConstraints(max_length=64)] | None = None
    start: datetime
    end: datetime | None = None
    value: float | None = None
    unit: str | None = None
    duration_seconds: float | None = Field(default=None, ge=0)
    #: Bundle ID or package name of the app that wrote the record to the device store.
    source_origin: Annotated[str, StringConstraints(max_length=240)] | None = None


class NativeHandoffEnvelope(ContractModel):
    handoff_version: str
    envelope_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{16,64}$")]  # unique per envelope
    platform: NativePlatform
    tenant_id: str
    subject_id: str
    consent_grant_id: _Label
    created_at: datetime
    device_supported: bool
    bridge_version: Annotated[str, StringConstraints(max_length=32)]
    permissions: tuple[PermissionGrant, ...] = Field(max_length=256)
    records: tuple[NativeRecord, ...] = Field(default=(), max_length=10_000)
    deleted_record_ids: tuple[_Label, ...] = Field(default=(), max_length=10_000)
    change_token_expired: bool = False
    next_page_token: Annotated[str, StringConstraints(max_length=512)] | None = None


class HandoffIssue(ContractModel):
    code: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{2,63}$")]
    index: int | None = None


class HandoffResult(ContractModel):
    platform: NativePlatform
    records: tuple[Any, ...] = ()
    deleted_source_record_ids: tuple[str, ...] = ()
    issues: tuple[HandoffIssue, ...] = ()
    resync_required: bool = False
    next_page_token: str | None = None
    #: Tenant and subject the envelope was accepted for.
    scope: RecordScope | None = None

    def deletes(self, record: CanonicalRecord) -> bool:
        """Whether a deletion notice in this result covers ``record``.

        A notice counts only for the same tenant, subject and source. It also covers the ``<record id>/<index>``
        samples of a series. Use this instead of comparing IDs, so that one connection cannot delete another's data.
        """
        stored = record.provenance
        if record.scope != self.scope or stored.source_id != SOURCE_FOR_PLATFORM[self.platform]:
            return False
        sid = stored.source_record_id or ""
        return any(sid == notice or sid.startswith(f"{notice}/") for notice in self.deleted_source_record_ids)


def sign_envelope(payload: bytes, key: bytes) -> str:
    """Signature the native bridge attaches (consumer-provisioned key). Exposed for tests and the bridges' docs."""
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


class HandoffReplayGuard(Protocol):
    def first_use(self, key: str, *, now: datetime, horizon: datetime) -> bool:
        """Record ``key`` and return True if it was not seen before; entries may be forgotten after ``horizon``."""
        ...


class InMemoryReplayGuard:
    """Process-local replay guard. Multi-process deployments must supply a shared durable guard."""

    def __init__(self, max_entries: int = 100_000) -> None:
        self._seen: OrderedDict[str, datetime] = OrderedDict()
        self._max = max_entries
        self._lock = threading.Lock()

    def first_use(self, key: str, *, now: datetime, horizon: datetime) -> bool:
        with self._lock:
            while self._seen and next(iter(self._seen.values())) < now:
                self._seen.popitem(last=False)
            if key in self._seen:
                return False
            if len(self._seen) >= self._max:  # never evict a live entry: that would reopen a replay window
                raise RateLimitedError(details={"reason": "handoff_replay_guard_full"})
            self._seen[key] = horizon
            return True


class NativeHandoffReceiver:
    MAX_BYTES = 8 * 1024 * 1024

    def __init__(
        self,
        sdk: HealthConnect,
        key: bytes,
        *,
        replay_guard: HandoffReplayGuard | None = None,
        max_age: timedelta = timedelta(minutes=10),
        max_clock_skew: timedelta = timedelta(minutes=2),
        allowed_origins: Iterable[str] = (),
    ) -> None:
        if len(key) < 32:
            raise ValueError("handoff key must be at least 32 bytes")
        if isinstance(allowed_origins, str):  # a bare string would silently become a set of characters
            raise ConfigurationError("allowed_origins must be a collection of origin identifiers.")
        origins: set[str] = set()
        for raw in allowed_origins:
            origin = canonical_origin(raw)
            if origin is None or is_held_origin(raw):
                raise ConfigurationError("allowed_origins contains an invalid or policy-held origin.")
            origins.add(origin)
        self._origins = frozenset(origins)
        self._sdk = sdk
        self._key = key
        self._replay = replay_guard or InMemoryReplayGuard()
        self._max_age = max_age
        self._skew = max_clock_skew

    def receive(self, ctx: RequestContext, payload: bytes, signature: str) -> HandoffResult:
        if len(payload) > self.MAX_BYTES:
            raise ContractValidationError("Handoff payload too large.", code="HC-VAL-002")
        expected = sign_envelope(payload, self._key).encode()
        if not isinstance(signature, str) or not hmac.compare_digest(expected, signature.encode("utf-8", "replace")):
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "bad_handoff_signature"})
        try:
            env = NativeHandoffEnvelope.model_validate(json.loads(payload.decode("utf-8")))
        except (UnicodeDecodeError, ValueError, ValidationError, RecursionError):
            # Not chained: a validation error prints its input, which is health data here.
            raise ContractValidationError("Handoff envelope failed validation.") from None
        if env.handoff_version not in SUPPORTED_HANDOFF_VERSIONS:
            raise ContractValidationError("Unsupported handoff version.", code="HC-VAL-003")
        if SOURCE_FOR_PLATFORM[env.platform] != ctx.source_id or (env.tenant_id, env.subject_id) != (
            ctx.tenant_id,
            ctx.subject_id,
        ):
            raise AuthorizationError(code="HC-AUTH-002", details={"reason": "envelope_scope_mismatch"})
        now = self._sdk.clock.now()
        created = env.created_at
        if created.tzinfo is None or created.utcoffset() is None:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "handoff_naive_timestamp"})
        if created > now + self._skew or created < now - self._max_age:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "handoff_stale"})
        replay_key = hashlib.sha256(
            "\x1f".join((ctx.tenant_id, ctx.subject_id, ctx.source_id, env.envelope_id)).encode()
        ).hexdigest()
        if not self._replay.first_use(replay_key, now=now, horizon=now + self._max_age + self._skew):
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "handoff_replay"})
        if not env.device_supported:
            return HandoffResult(platform=env.platform, issues=(HandoffIssue(code="DEVICE_UNSUPPORTED"),))
        granted = {p.native_type for p in env.permissions if p.granted}
        type_map = TYPE_MAP[env.platform]
        issues: list[HandoffIssue] = []
        accepted: list[tuple[int, NativeRecord, tuple[str, str, DataCategory, str]]] = []
        for i, rec in enumerate(env.records):
            spec = type_map.get(rec.native_type)
            if rec.native_type not in granted:
                issues.append(HandoffIssue(code="TYPE_NOT_AUTHORIZED", index=i))  # revoked or never granted: no export
            elif spec is None:
                issues.append(HandoffIssue(code="TYPE_UNSUPPORTED", index=i))
            elif (origin_issue := self._origin_issue(rec.source_origin)) is not None:
                issues.append(HandoffIssue(code=origin_issue, index=i))
            else:
                accepted.append((i, rec, spec))
        cats = {spec[2] for _, _, spec in accepted}
        actionable = bool(env.deleted_record_ids or env.change_token_expired or env.next_page_token)
        if actionable:
            # Deletion notices, resync flags and page tokens are not tied to a record type, so they are
            # authorized against every granted, supported category as well as the accepted records'.
            cats |= {type_map[t][2] for t in granted if t in type_map}
            if not cats:
                return HandoffResult(platform=env.platform, issues=(*issues, HandoffIssue(code="NOT_AUTHORIZED")))
        for cat in sorted(cats):  # per category: the envelope's grant must be the grant that allows *this* category
            decision = self._sdk.engine.decide(ctx, Operation.STORE, {cat})
            if not decision.allowed:
                raise PolicyDeniedError(
                    code=denial_code(decision), details={"reasons": ",".join(decision.reasons)[:256]}
                )
            if env.consent_grant_id not in decision.consent_grant_ids:
                raise AuthorizationError(code="HC-AUTH-003", details={"reason": "consent_grant_mismatch"})
        records: list[CanonicalRecord] = []
        for i, rec, spec in accepted:
            try:
                records.append(self._map(ctx, env, rec, spec))
            except (ValueError, ArithmeticError, ContractValidationError):
                issues.append(HandoffIssue(code="RECORD_INVALID", index=i))
        if env.change_token_expired:
            issues.append(HandoffIssue(code="CHANGE_TOKEN_EXPIRED"))
        deleted = tuple(f"{env.platform.value}:{d}" for d in env.deleted_record_ids)
        return HandoffResult(
            platform=env.platform,
            records=tuple(records),
            deleted_source_record_ids=deleted,
            issues=tuple(issues),
            resync_required=env.change_token_expired,
            next_page_token=env.next_page_token,
            scope=ctx.scope,
        )

    def _origin_issue(self, origin: str | None) -> str | None:
        """Why a record's originating app is refused, or None. The origin itself is never echoed back."""
        if origin is None or not origin.strip():
            return "ORIGIN_MISSING"
        if is_held_origin(origin):
            return "ORIGIN_POLICY_HOLD"
        return None if origin_admitted(origin, self._origins) else "ORIGIN_NOT_ALLOWED"

    def _map(
        self,
        ctx: RequestContext,
        env: NativeHandoffEnvelope,
        rec: NativeRecord,
        spec: tuple[str, str, DataCategory, str],
    ) -> CanonicalRecord:
        kind, name, _cat, unit = spec
        if rec.value is not None and rec.unit is not None and rec.unit != unit:
            raise ContractValidationError("Unexpected native unit.")
        sid = f"{env.platform.value}:{rec.source_record_id}"
        prov = Provenance(
            source_id=ctx.source_id,
            source_namespace=env.platform.value,
            source_record_id=sid,
            source_record_version=rec.source_version,
            adapter_id=f"native.{env.platform.value}",
            adapter_version=env.bridge_version,
            sdk_version=__version__,
            ingested_at=self._sdk.clock.now(),
            consent_grant_id=env.consent_grant_id,
            lineage=(
                TransformationStep(
                    step="native.handoff",
                    component="mobile.handoff",
                    component_version=__version__,
                    note=f"origin:{canonical_origin(rec.source_origin or '')}",
                ),
            ),
        )
        interval = TimeInterval(start=from_aware(rec.start), end=from_aware(rec.end) if rec.end else None)
        rid = scoped_record_id(ctx.scope, ctx.source_id, sid, rec.source_version)
        if kind == "activity":
            return ActivityRecord(
                record_id=rid,
                scope=ctx.scope,
                provenance=prov,
                interval=interval,
                sport=SportType(name),
                source_sport=rec.native_type,
                distance=measure(rec.value, unit),
                elapsed_time=measure(rec.duration_seconds, "s"),
            )
        metric = WellnessMetric(name)
        aggregate = interval.end is not None
        return WellnessObservation(
            record_id=rid,
            scope=ctx.scope,
            provenance=prov,
            interval=interval,
            metric=metric,
            source_metric_name=rec.native_type,
            kind=ObservationKind.AGGREGATE if aggregate else ObservationKind.SAMPLE,
            aggregation=Aggregation.SUM
            if metric in _SUMMED and aggregate
            else Aggregation.POINT
            if not aggregate
            else Aggregation.UNKNOWN,
            value=measure(rec.value, unit),
            method="device" if metric is WellnessMetric.RESTING_HEART_RATE else _METHOD.get(rec.native_type),
        )
