"""AI disclosure permission enforcement (HC-SDK-075).

The SDK makes an explicit, separate decision before any canonical data is handed to an AI
assistant (LLM, MCP tool result, agent context). It has no AI or MCP dependency: it returns
a decision plus filtered, identifier-free projections that the consumer may pass on.

Rules (deny by default):
- context purpose must be ``ai_disclosure`` and destination ``ai_assistant``;
- each record's own category must be authorized by both source policy and consent for AI
  disclosure; otherwise the record is excluded;
- secondary categories (location, heart rate, energy, extensions) are evaluated separately and
  their fields are withheld when not authorized;
- identity, secret and unknown fields are never disclosed; precise location only with an explicit
  ``ai_location_allowed`` policy *and* consent.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from koras_health_connect.abstractions.contracts import (
    ContractModel,
    Destination,
    Operation,
    OperationOutcome,
    Purpose,
    RequestContext,
)
from koras_health_connect.models.base import CanonicalRecord
from koras_health_connect.privacy.audit import AuditAction, AuditLogger
from koras_health_connect.privacy.engine import PolicyEngine
from koras_health_connect.privacy.isolation import assert_same_scope
from koras_health_connect.privacy.retention import RetentionEvaluator
from koras_health_connect.privacy.sensitive import disclosure_projection

#: Provenance fields that may accompany AI payloads (source attribution without identifiers).
_PROVENANCE_ALLOWLIST = ("source_id",)


class RecordDisclosure(ContractModel):
    record_type: str
    disclosed: bool
    withheld_categories: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()


class AIDisclosureDecision(ContractModel):
    allowed: bool
    destination: Destination
    records_considered: int
    records_disclosed: int
    reasons: tuple[str, ...] = ()
    per_record: tuple[RecordDisclosure, ...] = ()
    payload: tuple[dict[str, Any], ...] = ()


class AIDisclosureGate:
    """``retention`` excludes records past their retention period; ``audit`` records every decision
    before a payload is returned (a required audit sink failure blocks the disclosure)."""

    def __init__(
        self, engine: PolicyEngine, *, retention: RetentionEvaluator | None = None, audit: AuditLogger | None = None
    ) -> None:
        self._engine = engine
        self._retention = retention
        self._audit = audit

    def evaluate(
        self,
        ctx: RequestContext,
        records: Sequence[CanonicalRecord],
        *,
        include_paths: Iterable[str] | None = None,
    ) -> AIDisclosureDecision:
        if ctx.purpose is not Purpose.AI_DISCLOSURE or ctx.destination is not Destination.AI_ASSISTANT:
            if self._audit is not None:
                self._audit.record(
                    ctx, AuditAction.AI_DISCLOSURE, OperationOutcome.DENIED, reasons=("context_not_ai_disclosure",)
                )
            return AIDisclosureDecision(
                allowed=False,
                destination=ctx.destination,
                records_considered=len(records),
                records_disclosed=0,
                reasons=("context_not_ai_disclosure",),
            )
        includes = tuple(include_paths) if include_paths is not None else None
        per: list[RecordDisclosure] = []
        payload: list[dict[str, Any]] = []
        for record in records:
            assert_same_scope(ctx, record.scope)
            if record.provenance.source_id != ctx.source_id:
                per.append(
                    RecordDisclosure(record_type=record.RECORD_TYPE, disclosed=False, reasons=("source_mismatch",))
                )
                continue
            if self._retention is not None and self._retention.evaluate(record).expired:
                per.append(
                    RecordDisclosure(record_type=record.RECORD_TYPE, disclosed=False, reasons=("retention_expired",))
                )
                continue
            primary = record.required_categories & {type(record).CATEGORY} or {type(record).CATEGORY}
            if hasattr(record, "data_category"):
                primary = {record.data_category}
            primary_decision = self._engine.decide(ctx, Operation.AI_DISCLOSE, primary)
            if not primary_decision.allowed:
                per.append(
                    RecordDisclosure(record_type=record.RECORD_TYPE, disclosed=False, reasons=primary_decision.reasons)
                )
                continue
            allowed = set(primary)
            withheld: list[str] = []
            for cat in sorted(record.required_categories - set(primary)):
                if self._engine.decide(ctx, Operation.AI_DISCLOSE, [cat]).allowed:
                    allowed.add(cat)
                else:
                    withheld.append(cat.value)
            policy = self._engine.policies.get(ctx.source_id)
            namespaces = policy.extension_namespaces if policy is not None and policy.ai_extensions_allowed else ()
            body = disclosure_projection(
                record,
                allowed_categories=allowed,
                allowed_extension_namespaces=namespaces,
                provenance_fields=_PROVENANCE_ALLOWLIST,
                include_paths=includes,
            )
            payload.append(body)
            per.append(
                RecordDisclosure(record_type=record.RECORD_TYPE, disclosed=True, withheld_categories=tuple(withheld))
            )
        disclosed = sum(1 for p in per if p.disclosed)
        if self._audit is not None:
            self._audit.record(
                ctx,
                AuditAction.AI_DISCLOSURE,
                OperationOutcome.SUCCESS if disclosed else OperationOutcome.DENIED,
                record_count=disclosed,
                reasons=tuple(sorted({r for p in per for r in p.reasons}))[:16],
            )
        return AIDisclosureDecision(
            allowed=disclosed > 0,
            destination=ctx.destination,
            records_considered=len(records),
            records_disclosed=disclosed,
            reasons=() if disclosed else ("no_record_authorized",),
            per_record=tuple(per),
            payload=tuple(payload),
        )
