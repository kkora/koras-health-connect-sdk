"""Data retention enforcement (HC-SDK-077).

The SDK computes retention decisions from the source policy's per-category maximum age and the
record's ingestion time. Expired records are denied for any read/disclosure through SDK
interfaces even if the consumer backend still holds them. The SDK does not delete data or
assert backend compliance; it returns explicit deletion obligations for the consumer.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta
from enum import StrEnum

from koras_health_connect.abstractions.contracts import ContractModel, DataCategory, RequestContext
from koras_health_connect.core.clock import Clock, SystemClock
from koras_health_connect.core.errors import PolicyDeniedError
from koras_health_connect.models.base import CanonicalRecord
from koras_health_connect.privacy.isolation import assert_same_scope
from koras_health_connect.privacy.source_policy import PolicyRegistry


class RetentionObligation(StrEnum):
    NONE = "none"  # no maximum age defined by policy
    DELETE_AFTER = "delete_after"  # delete at expires_at
    DELETE_NOW = "delete_now"  # already expired
    UNKNOWN_POLICY = "unknown_policy"  # no policy: treat as expired / deny


class RetentionDecision(ContractModel):
    record_id: str
    expired: bool
    obligation: RetentionObligation
    governing_category: DataCategory | None = None
    max_age_days: int | None = None
    expires_at: datetime | None = None
    policy_version: str | None = None


class RetentionEvaluator:
    def __init__(self, policies: PolicyRegistry, clock: Clock | None = None) -> None:
        self._policies = policies
        self._clock = clock or SystemClock()

    def evaluate(self, record: CanonicalRecord) -> RetentionDecision:
        policy = self._policies.get(record.provenance.source_id)
        if policy is None:
            return RetentionDecision(
                record_id=record.record_id, expired=True, obligation=RetentionObligation.UNKNOWN_POLICY
            )
        # The strictest (shortest) limit across every category the record contains governs.
        limits = [
            (policy.retention_max_age_days[c], c)
            for c in record.required_categories
            if c in policy.retention_max_age_days
        ]
        if not limits:
            return RetentionDecision(
                record_id=record.record_id,
                expired=False,
                obligation=RetentionObligation.NONE,
                policy_version=policy.policy_version,
            )
        days, category = min(limits, key=lambda x: (x[0], x[1].value))
        expires_at = record.provenance.ingested_at + timedelta(days=days)
        expired = self._clock.now() >= expires_at
        return RetentionDecision(
            record_id=record.record_id,
            expired=expired,
            obligation=RetentionObligation.DELETE_NOW if expired else RetentionObligation.DELETE_AFTER,
            governing_category=category,
            max_age_days=days,
            expires_at=expires_at,
            policy_version=policy.policy_version,
        )

    def check_readable(self, ctx: RequestContext, record: CanonicalRecord) -> RetentionDecision:
        """Raise HC-POL-001 if the record is expired or has no known policy."""
        assert_same_scope(ctx, record.scope)
        decision = self.evaluate(record)
        if decision.expired:
            raise PolicyDeniedError(
                "Record retention period has ended.", details={"obligation": decision.obligation.value}
            )
        return decision

    def filter_readable(self, ctx: RequestContext, records: Iterable[CanonicalRecord]) -> list[CanonicalRecord]:
        out = []
        for r in records:
            assert_same_scope(ctx, r.scope)
            if not self.evaluate(r).expired:
                out.append(r)
        return out

    def due_for_deletion(self, records: Iterable[CanonicalRecord]) -> list[RetentionDecision]:
        return [d for d in (self.evaluate(r) for r in records) if d.expired]
