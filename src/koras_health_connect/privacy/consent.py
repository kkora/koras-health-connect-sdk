"""Consent and permission management (HC-SDK-022).

Consent grants are issued and authenticated by the consumer. The SDK evaluates them; it does
not issue them. A grant is honoured only if it verifies against a consumer-supplied
``GrantVerifier`` (for example ``HmacGrantVerifier``). Consent never widens a source policy:
the policy engine intersects both (HC-SDK-074/082).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
from collections.abc import Iterable, Sequence
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Protocol, runtime_checkable

from pydantic import Field, StringConstraints, field_validator, model_validator

from koras_health_connect.abstractions.contracts import (
    ContractModel,
    DataCategory,
    Destination,
    Purpose,
    RequestContext,
    ScopedId,
    SourceId,
)
from koras_health_connect.core.clock import Clock, SystemClock


class ConsentGrant(ContractModel):
    """A versioned, consumer-issued grant bound to tenant, subject and source."""

    grant_id: ScopedId
    version: int = Field(ge=1)
    tenant_id: ScopedId
    subject_id: ScopedId
    source_id: SourceId
    connection_id: ScopedId | None = None
    categories: frozenset[DataCategory]
    purposes: frozenset[Purpose]
    destinations: frozenset[Destination]
    scopes: frozenset[Annotated[str, StringConstraints(max_length=128)]] = frozenset()
    issued_at: datetime
    expires_at: datetime | None = None
    issuer: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    revoked_at: datetime | None = None
    signature: str | None = Field(default=None, repr=False)

    @field_validator("issued_at", "expires_at", "revoked_at")
    @classmethod
    def _aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("timestamps must be timezone-aware")
        return v

    @model_validator(mode="after")
    def _non_empty(self) -> ConsentGrant:
        if not self.categories or not self.purposes or not self.destinations:
            raise ValueError("grant must name at least one category, purpose and destination")
        if self.expires_at is not None and self.expires_at <= self.issued_at:
            raise ValueError("expires_at must be after issued_at")
        return self

    def signing_payload(self) -> bytes:
        """Canonical bytes covered by the signature (all fields except signature and revocation)."""
        data = self.model_dump(mode="json", exclude={"signature", "revoked_at"})
        for key in ("categories", "purposes", "destinations", "scopes"):
            data[key] = sorted(data[key])
        return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


@runtime_checkable
class GrantVerifier(Protocol):
    def verify(self, grant: ConsentGrant) -> bool: ...


class HmacGrantVerifier:
    """HMAC-SHA256 verifier for grants issued by a trusted consumer component.

    ``key`` is a consumer secret (never logged). Only grants from ``trusted_issuers`` verify.
    """

    def __init__(self, key: bytes, trusted_issuers: Iterable[str]) -> None:
        if len(key) < 32:
            raise ValueError("HMAC key must be at least 32 bytes")
        self._key = key
        self._issuers = frozenset(trusted_issuers)

    def sign(self, grant: ConsentGrant) -> ConsentGrant:
        sig = hmac.new(self._key, grant.signing_payload(), hashlib.sha256).hexdigest()
        return grant.model_copy(update={"signature": sig})

    def verify(self, grant: ConsentGrant) -> bool:
        if grant.issuer not in self._issuers or not grant.signature:
            return False
        expected = hmac.new(self._key, grant.signing_payload(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, grant.signature)

    def __repr__(self) -> str:
        return f"HmacGrantVerifier(issuers={sorted(self._issuers)})"


class ConsentStore(Protocol):
    """Consumer-provided consent persistence.

    ``grants_for`` may return several versions of a grant; the evaluator honours only the
    highest version per ``grant_id`` and treats a revocation on any version as revoking the grant.
    """

    def grants_for(self, tenant_id: str, subject_id: str, source_id: str) -> Sequence[ConsentGrant]: ...

    def get(self, tenant_id: str, subject_id: str, grant_id: str) -> ConsentGrant | None: ...

    def put(self, grant: ConsentGrant) -> None: ...

    def revoke(self, tenant_id: str, subject_id: str, grant_id: str, at: datetime) -> ConsentGrant | None: ...


class InMemoryConsentStore:
    """Reference consent store (tests, samples). Grants are keyed by scope; versions supersede."""

    def __init__(self) -> None:
        self._grants: dict[tuple[str, str], dict[str, ConsentGrant]] = {}
        self._lock = threading.RLock()

    def grants_for(self, tenant_id: str, subject_id: str, source_id: str) -> Sequence[ConsentGrant]:
        with self._lock:
            return [g for g in self._grants.get((tenant_id, subject_id), {}).values() if g.source_id == source_id]

    def get(self, tenant_id: str, subject_id: str, grant_id: str) -> ConsentGrant | None:
        with self._lock:
            return self._grants.get((tenant_id, subject_id), {}).get(grant_id)

    def all_for(self, tenant_id: str, subject_id: str) -> Sequence[ConsentGrant]:
        with self._lock:
            return list(self._grants.get((tenant_id, subject_id), {}).values())

    def put(self, grant: ConsentGrant) -> None:
        with self._lock:
            scope = self._grants.setdefault((grant.tenant_id, grant.subject_id), {})
            current = scope.get(grant.grant_id)
            if current is not None and current.version >= grant.version:
                raise ValueError("grant version must increase")
            scope[grant.grant_id] = grant

    def revoke(self, tenant_id: str, subject_id: str, grant_id: str, at: datetime) -> ConsentGrant | None:
        with self._lock:
            scope = self._grants.get((tenant_id, subject_id), {})
            grant = scope.get(grant_id)
            if grant is None:
                return None
            if grant.revoked_at is None:
                grant = grant.model_copy(update={"revoked_at": at})
                scope[grant_id] = grant
            return grant


class ConsentReason(StrEnum):
    GRANTED = "granted"
    NO_GRANT = "no_grant"
    UNTRUSTED = "untrusted_or_unsigned"
    EXPIRED = "expired"
    REVOKED = "revoked"
    NOT_YET_VALID = "not_yet_valid"
    CATEGORY_MISMATCH = "category_mismatch"
    PURPOSE_MISMATCH = "purpose_mismatch"
    DESTINATION_MISMATCH = "destination_mismatch"
    CONNECTION_MISMATCH = "connection_mismatch"
    SCOPE_MISMATCH = "scope_mismatch"


class ConsentDecision(ContractModel):
    allowed: bool
    reason: ConsentReason
    grant_id: str | None = None
    grant_version: int | None = None
    expires_at: datetime | None = None


class ConsentEvaluator:
    """Evaluate consumer grants for a context, category and optional scope. Deny by default."""

    def __init__(self, store: ConsentStore, verifier: GrantVerifier, clock: Clock | None = None) -> None:
        self._store = store
        self._verifier = verifier
        self._clock = clock or SystemClock()

    def evaluate(
        self, ctx: RequestContext, category: DataCategory, *, required_scope: str | None = None
    ) -> ConsentDecision:
        now = self._clock.now()
        grants = self._store.grants_for(ctx.tenant_id, ctx.subject_id, ctx.source_id)
        if not grants:
            return ConsentDecision(allowed=False, reason=ConsentReason.NO_GRANT)
        # Only the highest version of each grant_id is evaluated; a lower version is never a
        # fallback. A revocation recorded on any version applies to that grant_id as a whole.
        latest: dict[str, ConsentGrant] = {}
        revoked_ids: set[str] = set()
        for g in grants:
            if g.revoked_at is not None and g.revoked_at <= now:
                revoked_ids.add(g.grant_id)
            if g.grant_id not in latest or g.version > latest[g.grant_id].version:
                latest[g.grant_id] = g
        failures: list[ConsentReason] = []
        for grant in sorted(latest.values(), key=lambda g: g.grant_id):
            if grant.grant_id in revoked_ids:
                failures.append(ConsentReason.REVOKED)
                continue
            reason = self._check(grant, ctx, category, required_scope, now)
            if reason is ConsentReason.GRANTED:
                return ConsentDecision(
                    allowed=True,
                    reason=reason,
                    grant_id=grant.grant_id,
                    grant_version=grant.version,
                    expires_at=grant.expires_at,
                )
            failures.append(reason)
        priority = list(ConsentReason)
        return ConsentDecision(allowed=False, reason=min(failures, key=priority.index))

    def _check(
        self,
        grant: ConsentGrant,
        ctx: RequestContext,
        category: DataCategory,
        required_scope: str | None,
        now: datetime,
    ) -> ConsentReason:
        if (grant.tenant_id, grant.subject_id, grant.source_id) != (ctx.tenant_id, ctx.subject_id, ctx.source_id):
            return ConsentReason.NO_GRANT
        try:
            trusted = self._verifier.verify(grant)
        except Exception:  # noqa: BLE001 - verifier failure must deny, never allow
            trusted = False
        if not trusted:
            return ConsentReason.UNTRUSTED
        if grant.revoked_at is not None and grant.revoked_at <= now:
            return ConsentReason.REVOKED
        if grant.issued_at > now:
            return ConsentReason.NOT_YET_VALID
        if grant.expires_at is not None and grant.expires_at <= now:
            return ConsentReason.EXPIRED
        if grant.connection_id is not None and grant.connection_id != ctx.connection_id:
            return ConsentReason.CONNECTION_MISMATCH
        if category not in grant.categories:
            return ConsentReason.CATEGORY_MISMATCH
        if ctx.purpose not in grant.purposes:
            return ConsentReason.PURPOSE_MISMATCH
        if ctx.destination not in grant.destinations:
            return ConsentReason.DESTINATION_MISMATCH
        if required_scope is not None and required_scope not in grant.scopes:
            return ConsentReason.SCOPE_MISMATCH
        return ConsentReason.GRANTED
