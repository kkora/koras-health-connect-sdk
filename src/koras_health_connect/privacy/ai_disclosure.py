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
    DataCategory,
    Destination,
    Operation,
    Purpose,
    RequestContext,
)
from koras_health_connect.models.base import CanonicalRecord
from koras_health_connect.privacy.classification import Sensitivity
from koras_health_connect.privacy.engine import PolicyEngine
from koras_health_connect.privacy.isolation import assert_same_scope
from koras_health_connect.privacy.sensitive import project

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
    def __init__(self, engine: PolicyEngine) -> None:
        self._engine = engine

    def evaluate(
        self,
        ctx: RequestContext,
        records: Sequence[CanonicalRecord],
        *,
        include_paths: Iterable[str] | None = None,
    ) -> AIDisclosureDecision:
        if ctx.purpose is not Purpose.AI_DISCLOSURE or ctx.destination is not Destination.AI_ASSISTANT:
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
            permitted = {Sensitivity.ORDINARY, Sensitivity.OPERATIONAL, Sensitivity.HEALTH}
            if DataCategory.LOCATION in allowed:
                permitted.add(Sensitivity.LOCATION)
            if DataCategory.PROVIDER_EXTENSION in allowed:
                permitted.add(Sensitivity.RESTRICTED_UNKNOWN)
            body = project(record, permitted=permitted, allowed_categories=allowed, include_paths=includes)
            body.pop("scope", None)
            body.pop("record_id", None)
            prov = body.get("provenance")
            if isinstance(prov, dict):
                body["provenance"] = {k: v for k, v in prov.items() if k in _PROVENANCE_ALLOWLIST}
            if DataCategory.PROVIDER_EXTENSION not in allowed:
                body.pop("extensions", None)
            payload.append(body)
            per.append(
                RecordDisclosure(record_type=record.RECORD_TYPE, disclosed=True, withheld_categories=tuple(withheld))
            )
        disclosed = sum(1 for p in per if p.disclosed)
        return AIDisclosureDecision(
            allowed=disclosed > 0,
            destination=ctx.destination,
            records_considered=len(records),
            records_disclosed=disclosed,
            reasons=() if disclosed else ("no_record_authorized",),
            per_record=tuple(per),
            payload=tuple(payload),
        )
