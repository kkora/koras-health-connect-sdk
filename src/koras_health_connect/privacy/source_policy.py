"""Provider-specific usage policies (HC-SDK-074).

A ``SourcePolicy`` is a versioned restriction set derived from reviewed source rights. It is
independent of consent: the engine requires *both*. The SDK ships restrictive baseline policies
for every catalogued source. Consumer configuration may only narrow them, except for the
documented activation path (a DISABLED/CANDIDATE source, or a user-file source, may be replaced
by a policy that carries an approval evidence reference). Policy-hold sources can never be
registered, replaced or widened.
"""

from __future__ import annotations

import re
import threading
import unicodedata
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, Self

from pydantic import Field, StringConstraints, model_validator

from koras_health_connect.abstractions.contracts import ContractModel, DataCategory, Destination, Purpose, SourceId
from koras_health_connect.core.errors import ConfigurationError, PolicyDeniedError


class SourceStatus(StrEnum):
    APPROVED = "approved"  # reviewed rights + evidence; live access possible if also enabled
    APPROVED_OFFLINE = "approved_offline"  # user-supplied offline files
    TEST_ONLY = "test_only"  # synthetic data only; refused in production mode
    CANDIDATE = "candidate"  # under review; denied
    DISABLED = "disabled"  # blocked pending external permission; denied
    POLICY_HOLD = "policy_hold"  # denied; cannot be activated by configuration


USABLE_STATUSES = frozenset({SourceStatus.APPROVED, SourceStatus.APPROVED_OFFLINE, SourceStatus.TEST_ONLY})
REPLACEABLE_STATUSES = frozenset({SourceStatus.DISABLED, SourceStatus.CANDIDATE, SourceStatus.APPROVED_OFFLINE})

#: Sources on policy hold (HC-SDK-002 Strava, HC-SDK-007 Oura). Enforced in code.
HELD_SOURCES: frozenset[str] = frozenset({"strava", "oura"})


def is_held(source_id: str) -> bool:
    """True for a held source or any ID that starts with a held name, whatever follows.

    Prefix matching is deliberately broad (``strava.api``, ``oura_v2``, ``stravaapi``, ``ouraring``): a
    false positive only denies access, while a missed variant would reopen a policy hold.
    """
    normalized = re.sub(r"[^a-z0-9]", "", source_id.lower())
    return any(normalized.startswith(name) for name in HELD_SOURCES)


def is_held_origin(origin: str) -> bool:
    """True if an app identifier (bundle ID or package name) belongs to a held provider's family.

    Every dot-, dash-, underscore- or colon-separated part is checked with ``is_held``, so ``com.strava`` and
    ``com.ouraring.oura`` are held. ``strava`` is held anywhere in the identifier; ``oura`` is not, because it occurs
    inside ordinary words. An app that copies held data and rewrites it under its own identifier cannot be detected
    here, which is why origins also need an explicit allowlist (ADR-015).
    """
    folded = unicodedata.normalize("NFKC", origin).casefold()
    if "strava" in re.sub(r"[^a-z0-9]", "", folded):
        return True
    return is_held(folded) or any(is_held(part) for part in re.split(r"[^a-z0-9]+", folded) if part)


#: Allowlist entry for records measured by Apple devices. The bridge labels each device ``<this>-<16 hex digits>``.
APPLE_DEVICE_ORIGIN = "com.apple.health.source"
_PHONE_ORIGIN = "com.android.healthconnect.phone"


def canonical_origin(origin: str) -> str | None:
    """The one spelling under which an app identifier is compared and stored, or None if it is not a valid one.

    Only plain ASCII identifiers are valid, so look-alike letters and invisible characters are refused. Identifiers
    of devices are never kept: the last part of ``com.android.healthconnect.phone.<ID>`` is dropped, and
    ``com.apple.health.<device UUID>`` is refused, because the bridge replaces it with a label that tells two devices
    apart without naming them. ``com.apple.health`` itself is Apple's Health app, which holds typed-in values.
    """
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", origin):
        return None
    lowered = origin.lower()
    if lowered.startswith(_PHONE_ORIGIN + "."):
        return _PHONE_ORIGIN
    if lowered.startswith("com.apple.health.") and lowered != APPLE_DEVICE_ORIGIN:
        return lowered if re.fullmatch(re.escape(APPLE_DEVICE_ORIGIN) + "-[0-9a-f]{16}", lowered) else None
    return lowered


def origin_admitted(origin: str, allowed: frozenset[str]) -> bool:
    """Whether a record's origin is on an allowlist of canonical origins.

    ``com.apple.health.source`` admits every labelled Apple device, but a record must carry a full label: without one,
    records of different devices would be stored as if they had a single source.
    """
    canonical = canonical_origin(origin)
    if canonical is None or canonical == APPLE_DEVICE_ORIGIN:
        return False
    return canonical in allowed or (canonical.startswith(APPLE_DEVICE_ORIGIN + "-") and APPLE_DEVICE_ORIGIN in allowed)


_Namespace = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,31}\.[a-z][a-z0-9_.]{1,63}$")]


class SourcePolicy(ContractModel):
    source_id: SourceId
    policy_version: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    status: SourceStatus
    allowed_categories: frozenset[DataCategory] = frozenset()
    allowed_purposes: frozenset[Purpose] = frozenset()
    allowed_destinations: frozenset[Destination] = frozenset()
    ai_disclosure_categories: frozenset[DataCategory] = frozenset()
    ai_location_allowed: bool = False
    ai_extensions_allowed: bool = False
    export_allowed: bool = False
    location_allowed: bool = False
    extension_namespaces: frozenset[_Namespace] = frozenset()
    retention_max_age_days: Mapping[DataCategory, Annotated[int, Field(ge=0, le=36_500)]] = Field(default_factory=dict)
    upstream_deletion_allowed: bool = False
    live_access: bool = False
    redistribution_allowed: bool = False
    valid_from: datetime | None = None
    expires_at: datetime | None = None
    approval_evidence_ref: Annotated[str, StringConstraints(max_length=256)] | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.status is SourceStatus.APPROVED and not self.approval_evidence_ref:
            raise ValueError("approved policies require an approval_evidence_ref")
        if is_held(self.source_id) and self.status is not SourceStatus.POLICY_HOLD:
            raise ValueError("held sources must remain on policy hold")
        if not self.ai_disclosure_categories <= self.allowed_categories:
            raise ValueError("AI disclosure categories must be a subset of allowed categories")
        if DataCategory.LOCATION in self.allowed_categories and not self.location_allowed:
            raise ValueError("location category requires location_allowed")
        if self.ai_location_allowed and DataCategory.LOCATION not in self.ai_disclosure_categories:
            raise ValueError("ai_location_allowed requires location in ai_disclosure_categories")
        for when in (self.valid_from, self.expires_at):
            if when is not None and when.tzinfo is None:
                raise ValueError("policy timestamps must be timezone-aware")
        return self

    def is_current(self, now: datetime) -> bool:
        if self.valid_from is not None and now < self.valid_from:
            return False
        return self.expires_at is None or now < self.expires_at

    @property
    def usable(self) -> bool:
        return self.status in USABLE_STATUSES


_NARROWABLE_SETS = (
    "allowed_categories",
    "allowed_purposes",
    "allowed_destinations",
    "ai_disclosure_categories",
    "extension_namespaces",
)
_NARROWABLE_FLAGS = (
    "ai_location_allowed",
    "ai_extensions_allowed",
    "export_allowed",
    "location_allowed",
    "upstream_deletion_allowed",
    "live_access",
    "redistribution_allowed",
)


def narrow(base: SourcePolicy, **changes: Any) -> SourcePolicy:
    """Return ``base`` narrowed by ``changes``. Any attempt to widen raises HC-CFG-001."""
    update: dict[str, Any] = {}
    for key, value in changes.items():
        if key in _NARROWABLE_SETS:
            new = frozenset(value)
            if not new <= getattr(base, key):
                raise ConfigurationError(
                    "Consumer configuration may only narrow a source policy.", details={"field": key}
                )
            update[key] = new
        elif key in _NARROWABLE_FLAGS:
            if bool(value) and not getattr(base, key):
                raise ConfigurationError(
                    "Consumer configuration may only narrow a source policy.", details={"field": key}
                )
            update[key] = bool(value)
        elif key == "retention_max_age_days":
            merged = dict(base.retention_max_age_days)
            for cat, days in dict(value).items():
                merged[cat] = min(days, merged.get(cat, days))
            update[key] = merged
        elif key == "expires_at":
            if base.expires_at is not None and (value is None or value > base.expires_at):
                raise ConfigurationError("Policy expiry may only be shortened.", details={"field": key})
            update[key] = value
        else:
            raise ConfigurationError("Unknown or non-narrowable policy field.", details={"field": key[:64]})
    if "allowed_categories" in update:
        update.setdefault("ai_disclosure_categories", base.ai_disclosure_categories & update["allowed_categories"])
        if DataCategory.LOCATION not in update["allowed_categories"]:
            update.setdefault("location_allowed", False)
    if update.get("location_allowed") is False:
        update["allowed_categories"] = update.get("allowed_categories", base.allowed_categories) - {
            DataCategory.LOCATION
        }
        update["ai_disclosure_categories"] = update.get("ai_disclosure_categories", base.ai_disclosure_categories) - {
            DataCategory.LOCATION
        }
        update["ai_location_allowed"] = False
    version = f"{base.policy_version}+narrowed"
    return base.validated_copy(policy_version=version[:64], **update)


_ALL_PURPOSES = frozenset(Purpose)
_ALL_DESTINATIONS = frozenset(Destination)
_DATA_CATEGORIES = frozenset(DataCategory) - {DataCategory.CONNECTION}
_FILE_CATEGORIES = frozenset(
    {
        DataCategory.ACTIVITY,
        DataCategory.WORKOUT,
        DataCategory.HEART_RATE,
        DataCategory.ENERGY,
        DataCategory.LOCATION,
        DataCategory.WELLNESS,
        DataCategory.SLEEP,
        DataCategory.BODY,
        DataCategory.NUTRITION,
    }
)
_FILE_PURPOSES = frozenset({Purpose.SYNC, Purpose.DISPLAY, Purpose.EXPORT, Purpose.ANALYTICS, Purpose.DELETION})
_FILE_DESTINATIONS = frozenset({Destination.CONSUMER_STORAGE, Destination.USER_DISPLAY, Destination.USER_EXPORT})

#: Catalogued providers (feature ID, source ID, status). See providers/catalog.py for detail.
PROVIDER_SOURCES: dict[str, SourceStatus] = {
    "garmin": SourceStatus.DISABLED,
    "strava": SourceStatus.POLICY_HOLD,
    "apple_healthkit": SourceStatus.DISABLED,
    "android_health_connect": SourceStatus.DISABLED,
    "fitbit": SourceStatus.DISABLED,
    "whoop": SourceStatus.DISABLED,
    "oura": SourceStatus.POLICY_HOLD,
    "polar": SourceStatus.DISABLED,
    "coros": SourceStatus.DISABLED,
    "samsung_health": SourceStatus.DISABLED,
    "suunto": SourceStatus.DISABLED,
    # Offline FIT import: disabled until FIT redistribution rights are resolved (HC-SDK-012, L-04).
    "file.fit": SourceStatus.DISABLED,
}

FILE_SOURCES = ("file.gpx", "file.tcx", "file.csv", "file.json")


def builtin_policies() -> list[SourcePolicy]:
    """Restrictive SDK-shipped baseline policies (version ``sdk-2026.12``)."""
    out = [
        SourcePolicy(
            source_id="synthetic",
            policy_version="sdk-2026.12",
            status=SourceStatus.TEST_ONLY,
            allowed_categories=_DATA_CATEGORIES,
            allowed_purposes=_ALL_PURPOSES,
            allowed_destinations=_ALL_DESTINATIONS,
            ai_disclosure_categories=_DATA_CATEGORIES - {DataCategory.LOCATION, DataCategory.PROVIDER_EXTENSION},
            export_allowed=True,
            location_allowed=True,
            extension_namespaces=frozenset({"synthetic.effort_label", "synthetic.device_score"}),
            retention_max_age_days={},
            approval_evidence_ref="synthetic-fixtures-only",
        )
    ]
    for source in FILE_SOURCES:
        out.append(
            SourcePolicy(
                source_id=source,
                policy_version="sdk-2026.12",
                status=SourceStatus.APPROVED_OFFLINE,
                allowed_categories=_FILE_CATEGORIES,
                allowed_purposes=_FILE_PURPOSES,
                allowed_destinations=_FILE_DESTINATIONS,
                export_allowed=True,
                location_allowed=True,
            )
        )
    for source, status in PROVIDER_SOURCES.items():
        out.append(SourcePolicy(source_id=source, policy_version="sdk-2026.12", status=status))
    return out


class PolicyRegistry:
    """Thread-safe registry of effective source policies."""

    def __init__(self, baseline: Iterable[SourcePolicy] | None = None) -> None:
        self._lock = threading.RLock()
        self._policies: dict[str, SourcePolicy] = {}
        for p in builtin_policies() if baseline is None else baseline:
            if p.source_id in self._policies:
                raise ConfigurationError("Duplicate baseline policy.", details={"source": p.source_id})
            self._policies[p.source_id] = p

    def get(self, source_id: str) -> SourcePolicy | None:
        with self._lock:
            return self._policies.get(source_id)

    def sources(self) -> list[str]:
        with self._lock:
            return sorted(self._policies)

    def restrict(self, source_id: str, **changes: Any) -> SourcePolicy:
        """Narrow an existing policy (consumer configuration)."""
        with self._lock:
            base = self._policies.get(source_id)
            if base is None:
                raise ConfigurationError("Unknown source.", details={"source": source_id[:64]})
            narrowed = narrow(base, **changes)
            self._policies[source_id] = narrowed
            return narrowed

    def register(self, policy: SourcePolicy) -> SourcePolicy:
        """Register a policy for a new source, or activate a replaceable one with evidence."""
        with self._lock:
            if is_held(policy.source_id):
                raise PolicyDeniedError(code="HC-POL-002", details={"source": policy.source_id})
            current = self._policies.get(policy.source_id)
            if current is not None:
                if current.status is SourceStatus.POLICY_HOLD:
                    raise PolicyDeniedError(code="HC-POL-002", details={"source": policy.source_id})
                if current.status not in REPLACEABLE_STATUSES:
                    raise ConfigurationError(
                        "Source policy already registered; use restrict() to narrow it.",
                        details={"source": policy.source_id},
                    )
                if not policy.approval_evidence_ref:
                    raise ConfigurationError(
                        "Replacing a baseline policy requires approval_evidence_ref.",
                        details={"source": policy.source_id},
                    )
            self._policies[policy.source_id] = policy
            return policy


def utcnow() -> datetime:
    return datetime.now(UTC)
