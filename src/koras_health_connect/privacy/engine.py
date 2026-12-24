"""Fail-closed data access policy engine (HC-SDK-082, ADR-005).

``PolicyEngine.decide`` intersects trusted context, source policy, consent, operation, data
categories and destination. It never raises: any missing input, unknown value or internal error
yields a DENY decision with typed reasons. ``require`` raises a typed ``PolicyDeniedError``.

ALLOW decisions are sealed with an HMAC (per-engine random key) so downstream components
(adapter reads, checkpoint commits) can verify that a decision was really issued by this engine
for this context and has not expired.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import uuid
from collections.abc import Iterable
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated

from pydantic import Field, StringConstraints

from koras_health_connect.abstractions.contracts import (
    ContractModel,
    DataCategory,
    Destination,
    Operation,
    Purpose,
    RequestContext,
)
from koras_health_connect.core.clock import Clock, SystemClock
from koras_health_connect.core.errors import PolicyDeniedError
from koras_health_connect.privacy.consent import ConsentEvaluator, ConsentReason
from koras_health_connect.privacy.source_policy import PolicyRegistry, SourcePolicy, SourceStatus, is_held


class DenyReason(StrEnum):
    INVALID_CONTEXT = "invalid_context"
    NO_CATEGORIES = "no_categories"
    UNKNOWN_SOURCE = "unknown_source"
    SOURCE_DISABLED = "source_disabled"
    SOURCE_POLICY_HOLD = "source_policy_hold"
    SOURCE_CANDIDATE = "source_candidate"
    TEST_ONLY_SOURCE = "test_only_source"
    POLICY_NOT_CURRENT = "policy_not_current"
    CATEGORY_NOT_ALLOWED = "category_not_allowed"
    PURPOSE_NOT_ALLOWED = "purpose_not_allowed"
    DESTINATION_NOT_ALLOWED = "destination_not_allowed"
    OPERATION_PURPOSE_MISMATCH = "operation_purpose_mismatch"
    OPERATION_DESTINATION_MISMATCH = "operation_destination_mismatch"
    REDISTRIBUTION_NOT_ALLOWED = "redistribution_not_allowed"
    LOCATION_NOT_ALLOWED = "location_not_allowed"
    EXTENSION_NOT_ALLOWED = "extension_not_allowed"
    AI_NOT_ALLOWED = "ai_not_allowed"
    EXPORT_NOT_ALLOWED = "export_not_allowed"
    UPSTREAM_NOT_ALLOWED = "upstream_not_allowed"
    LIVE_ACCESS_DISABLED = "live_access_disabled"
    CONSENT_DENIED = "consent_denied"
    POLICY_ERROR = "policy_error"


#: Operation → purposes it may be performed for.
OPERATION_PURPOSES: dict[Operation, frozenset[Purpose]] = {
    Operation.READ: frozenset({Purpose.SYNC, Purpose.DISPLAY, Purpose.ANALYTICS, Purpose.EXPORT, Purpose.SUPPORT}),
    Operation.NORMALIZE: frozenset({Purpose.SYNC, Purpose.DISPLAY, Purpose.ANALYTICS, Purpose.EXPORT}),
    Operation.STORE: frozenset({Purpose.SYNC}),
    Operation.DISPLAY: frozenset({Purpose.DISPLAY}),
    Operation.EXPORT: frozenset({Purpose.EXPORT}),
    Operation.AI_DISCLOSE: frozenset({Purpose.AI_DISCLOSURE}),
    Operation.DELETE: frozenset({Purpose.DELETION}),
    Operation.CONNECT: frozenset({Purpose.SYNC}),
}

#: Operation -> destinations it may target.
OPERATION_DESTINATIONS: dict[Operation, frozenset[Destination]] = {
    Operation.READ: frozenset({Destination.CONSUMER_STORAGE, Destination.USER_DISPLAY, Destination.USER_EXPORT}),
    Operation.NORMALIZE: frozenset({Destination.CONSUMER_STORAGE, Destination.USER_DISPLAY, Destination.USER_EXPORT}),
    Operation.STORE: frozenset({Destination.CONSUMER_STORAGE}),
    Operation.DISPLAY: frozenset({Destination.USER_DISPLAY}),
    Operation.EXPORT: frozenset({Destination.USER_EXPORT, Destination.THIRD_PARTY}),
    Operation.AI_DISCLOSE: frozenset({Destination.AI_ASSISTANT}),
    Operation.DELETE: frozenset({Destination.CONSUMER_STORAGE}),
    Operation.CONNECT: frozenset({Destination.CONSUMER_STORAGE}),
}

_STATUS_REASON = {
    SourceStatus.DISABLED: DenyReason.SOURCE_DISABLED,
    SourceStatus.POLICY_HOLD: DenyReason.SOURCE_POLICY_HOLD,
    SourceStatus.CANDIDATE: DenyReason.SOURCE_CANDIDATE,
}


class AccessDecision(ContractModel):
    decision_id: str
    allowed: bool
    operation: Operation
    source_id: str
    categories: frozenset[DataCategory]
    reasons: tuple[str, ...] = ()
    policy_version: str | None = None
    consent_grant_ids: tuple[str, ...] = ()
    context_fingerprint: str
    required_scope: str | None = None
    live_access: bool = False
    upstream: bool = False
    issued_at: datetime
    expires_at: datetime
    seal: Annotated[str, StringConstraints(max_length=128)] | None = Field(default=None, repr=False)

    def canonical_bytes(self) -> bytes:
        data = self.model_dump(mode="json", exclude={"seal"})
        data["categories"] = sorted(data["categories"])
        return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def context_fingerprint(ctx: RequestContext) -> str:
    """Stable hash of the identity-bearing context fields (no correlation ID)."""
    parts = (ctx.tenant_id, ctx.subject_id, ctx.source_id, ctx.connection_id or "", ctx.purpose, ctx.destination)
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


class PolicyEngine:
    def __init__(
        self,
        policies: PolicyRegistry,
        consent: ConsentEvaluator,
        *,
        clock: Clock | None = None,
        allow_test_only_sources: bool = True,
        live_network_allowed: bool = False,
        decision_ttl: timedelta = timedelta(minutes=5),
    ) -> None:
        self._policies = policies
        self._consent = consent
        self._clock = clock or SystemClock()
        self._allow_test_only = allow_test_only_sources
        self._live = live_network_allowed
        self._ttl = decision_ttl
        master = secrets.token_bytes(32)
        # Domain-separated keys: a decision seal can never be produced through the read-binding path.
        self._seal_key = hmac.new(master, b"koras-hc/decision-seal/v1", hashlib.sha256).digest()
        self._bind_key = hmac.new(master, b"koras-hc/read-binding/v1", hashlib.sha256).digest()

    @property
    def policies(self) -> PolicyRegistry:
        return self._policies

    # -- public API -------------------------------------------------------------------------
    def decide(
        self,
        ctx: RequestContext,
        operation: Operation,
        categories: Iterable[DataCategory],
        *,
        required_scope: str | None = None,
        live_access: bool = False,
        upstream: bool = False,
    ) -> AccessDecision:
        now = self._clock.now()
        try:
            cats = frozenset(categories)
            if not isinstance(ctx, RequestContext):
                return self._deny_raw(operation, now, DenyReason.INVALID_CONTEXT)
            reasons, policy, grants, expiries = self._evaluate(
                ctx, operation, cats, required_scope, live_access, upstream, now
            )
        except Exception:  # noqa: BLE001 - fail closed on any evaluation error
            return self._deny_raw(
                operation, now, DenyReason.POLICY_ERROR, ctx if isinstance(ctx, RequestContext) else None
            )
        decision = AccessDecision(
            decision_id=uuid.uuid4().hex,
            allowed=not reasons,
            operation=operation,
            source_id=ctx.source_id,
            categories=cats,
            reasons=tuple(reasons),
            policy_version=policy.policy_version if policy else None,
            consent_grant_ids=tuple(sorted(grants)),
            context_fingerprint=context_fingerprint(ctx),
            required_scope=required_scope,
            live_access=live_access,
            upstream=upstream,
            issued_at=now,
            # A decision never outlives the policy or any contributing consent grant.
            expires_at=min([now + self._ttl, *expiries]),
        )
        return self._seal(decision) if decision.allowed else decision

    def require(
        self,
        ctx: RequestContext,
        operation: Operation,
        categories: Iterable[DataCategory],
        *,
        required_scope: str | None = None,
        live_access: bool = False,
        upstream: bool = False,
    ) -> AccessDecision:
        decision = self.decide(
            ctx, operation, categories, required_scope=required_scope, live_access=live_access, upstream=upstream
        )
        if not decision.allowed:
            raise PolicyDeniedError(code=denial_code(decision), details={"reasons": ",".join(decision.reasons)[:256]})
        return decision

    def verify(
        self,
        decision: AccessDecision,
        ctx: RequestContext,
        *,
        operation: Operation | None = None,
        required_scope: str | None = None,
        live_access: bool | None = None,
        upstream: bool | None = None,
    ) -> bool:
        """True if ``decision`` is an unexpired ALLOW issued by this engine for ``ctx``.

        Callers pass the scope / live / upstream conditions they need; a decision issued for
        weaker conditions does not verify.
        """
        if not decision.allowed or not decision.seal:
            return False
        if operation is not None and decision.operation is not operation:
            return False
        if required_scope is not None and decision.required_scope != required_scope:
            return False
        if live_access and not decision.live_access:
            return False
        if upstream and not decision.upstream:
            return False
        if decision.context_fingerprint != context_fingerprint(ctx) or decision.source_id != ctx.source_id:
            return False
        if self._clock.now() >= decision.expires_at:
            return False
        if decision.expires_at - decision.issued_at > self._ttl:
            return False  # lifetime longer than this engine ever issues
        expected = hmac.new(self._seal_key, decision.canonical_bytes(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, decision.seal)

    def recheck(self, decision: AccessDecision, ctx: RequestContext) -> bool:
        """Verify the seal *and* re-evaluate now (detects revocation or expiry since issue)."""
        if not self.verify(decision, ctx):
            return False
        return self.decide(
            ctx,
            decision.operation,
            decision.categories,
            required_scope=decision.required_scope,
            live_access=decision.live_access,
            upstream=decision.upstream,
        ).allowed

    # -- internals ---------------------------------------------------------------------------
    def _evaluate(
        self,
        ctx: RequestContext,
        operation: Operation,
        cats: frozenset[DataCategory],
        required_scope: str | None,
        live_access: bool,
        upstream: bool,
        now: datetime,
    ) -> tuple[list[str], SourcePolicy | None, set[str], list[datetime]]:
        reasons: list[str] = []
        grants: set[str] = set()
        expiries: list[datetime] = []
        if not cats:
            return [DenyReason.NO_CATEGORIES], None, grants, expiries
        policy = self._policies.get(ctx.source_id)
        if policy is None:
            return [DenyReason.UNKNOWN_SOURCE], None, grants, expiries
        if policy.status in _STATUS_REASON:
            return [_STATUS_REASON[policy.status]], policy, grants, expiries
        if policy.status is SourceStatus.TEST_ONLY and not self._allow_test_only:
            return [DenyReason.TEST_ONLY_SOURCE], policy, grants, expiries
        if not policy.usable:
            return [DenyReason.SOURCE_DISABLED], policy, grants, expiries
        if not policy.is_current(now):
            return [DenyReason.POLICY_NOT_CURRENT], policy, grants, expiries
        if policy.expires_at is not None:
            expiries.append(policy.expires_at)
        if ctx.purpose not in OPERATION_PURPOSES[operation]:
            reasons.append(DenyReason.OPERATION_PURPOSE_MISMATCH)
        if ctx.destination not in OPERATION_DESTINATIONS[operation]:
            reasons.append(DenyReason.OPERATION_DESTINATION_MISMATCH)
        if ctx.destination is Destination.THIRD_PARTY and not policy.redistribution_allowed:
            reasons.append(DenyReason.REDISTRIBUTION_NOT_ALLOWED)
        if upstream and not policy.upstream_deletion_allowed:
            reasons.append(DenyReason.UPSTREAM_NOT_ALLOWED)
        if ctx.purpose not in policy.allowed_purposes:
            reasons.append(DenyReason.PURPOSE_NOT_ALLOWED)
        if ctx.destination not in policy.allowed_destinations:
            reasons.append(DenyReason.DESTINATION_NOT_ALLOWED)
        if not cats <= policy.allowed_categories:
            reasons.append(DenyReason.CATEGORY_NOT_ALLOWED)
        if DataCategory.LOCATION in cats and not policy.location_allowed:
            reasons.append(DenyReason.LOCATION_NOT_ALLOWED)
        if DataCategory.PROVIDER_EXTENSION in cats and not policy.extension_namespaces:
            reasons.append(DenyReason.EXTENSION_NOT_ALLOWED)
        if operation is Operation.AI_DISCLOSE or ctx.destination is Destination.AI_ASSISTANT:
            if ctx.destination is not Destination.AI_ASSISTANT or not cats <= policy.ai_disclosure_categories:
                reasons.append(DenyReason.AI_NOT_ALLOWED)
            if DataCategory.LOCATION in cats and not policy.ai_location_allowed:
                reasons.append(DenyReason.AI_NOT_ALLOWED)
            if DataCategory.PROVIDER_EXTENSION in cats and not policy.ai_extensions_allowed:
                reasons.append(DenyReason.AI_NOT_ALLOWED)
        exporting = (
            operation is Operation.EXPORT
            or ctx.purpose is Purpose.EXPORT
            or ctx.destination in (Destination.USER_EXPORT, Destination.THIRD_PARTY)
        )
        if exporting and not policy.export_allowed:
            reasons.append(DenyReason.EXPORT_NOT_ALLOWED)
        if live_access and not (self._live and policy.live_access and policy.status is SourceStatus.APPROVED):
            reasons.append(DenyReason.LIVE_ACCESS_DISABLED)
        # Consent is evaluated for every category, even if policy already denied, so that the
        # decision records all reasons; consent can never turn a policy denial into an allow.
        for cat in sorted(cats):
            cd = self._consent.evaluate(ctx, cat, required_scope=required_scope)
            if cd.allowed and cd.grant_id:
                grants.add(cd.grant_id)
                if cd.expires_at is not None:
                    expiries.append(cd.expires_at)
            else:
                reasons.append(f"{DenyReason.CONSENT_DENIED}:{cd.reason.value}")
        return list(dict.fromkeys(reasons)), policy, grants, expiries

    def credential_revocation_allowed(self, ctx: RequestContext) -> bool:
        """May the SDK ask ``ctx.source_id`` to revoke credentials it issued (HC-SDK-024)?

        Revoking a credential only *reduces* access, so it does not require consent (which is often exactly
        what was just withdrawn) nor ``upstream_deletion_allowed`` (which governs deleting provider data).
        It is still a live network call, so the source must be known, APPROVED, not held, current, permit
        live access, and live networking must be enabled for this SDK.
        """
        policy = self._policies.get(ctx.source_id)
        if policy is None or policy.status is not SourceStatus.APPROVED or is_held(ctx.source_id):
            return False
        return bool(self._live and policy.live_access and policy.usable and policy.is_current(self._clock.now()))

    def _deny_raw(
        self, operation: Operation, now: datetime, reason: DenyReason, ctx: RequestContext | None = None
    ) -> AccessDecision:
        return AccessDecision(
            decision_id=uuid.uuid4().hex,
            allowed=False,
            operation=operation if isinstance(operation, Operation) else Operation.READ,
            source_id=ctx.source_id if ctx else "unknown",
            categories=frozenset(),
            reasons=(reason,),
            context_fingerprint=context_fingerprint(ctx) if ctx else "none",
            issued_at=now,
            expires_at=now,
        )

    def _seal(self, decision: AccessDecision) -> AccessDecision:
        sig = hmac.new(self._seal_key, decision.canonical_bytes(), hashlib.sha256).hexdigest()
        return decision.model_copy(update={"seal": sig})

    def bind_read(self, decision: AccessDecision, ctx: RequestContext, payload: bytes, *, live_access: bool) -> str:
        """Bind a read request to a decision. Only verified READ decisions issued by this engine can be bound."""
        if not self.verify(decision, ctx, operation=Operation.READ, live_access=live_access or None):
            raise PolicyDeniedError("Decision cannot authorize this read.")
        return hmac.new(self._bind_key, payload, hashlib.sha256).hexdigest()

    def verify_binding(self, payload: bytes, binding: str) -> bool:
        expected = hmac.new(self._bind_key, payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, binding)

    def extension_namespaces(self, source_id: str) -> frozenset[str]:
        policy = self._policies.get(source_id)
        return policy.extension_namespaces if policy is not None and policy.usable else frozenset()


def denial_code(decision: AccessDecision) -> str:
    reasons = set(decision.reasons)
    if reasons & {DenyReason.SOURCE_DISABLED, DenyReason.SOURCE_POLICY_HOLD, DenyReason.SOURCE_CANDIDATE}:
        return "HC-POL-002"
    if DenyReason.POLICY_ERROR in reasons:
        return "HC-POL-004"
    if DenyReason.INVALID_CONTEXT in reasons:
        return "HC-AUTH-001"
    if reasons and all(r.startswith(DenyReason.CONSENT_DENIED) for r in reasons):
        return "HC-POL-003"
    return "HC-POL-001"


__all__ = [
    "OPERATION_DESTINATIONS",
    "OPERATION_PURPOSES",
    "AccessDecision",
    "ConsentReason",
    "DenyReason",
    "PolicyEngine",
    "context_fingerprint",
    "denial_code",
]
