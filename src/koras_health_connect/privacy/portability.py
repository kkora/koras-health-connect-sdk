"""Data portability (HC-SDK-081).

Exports policy-permitted canonical records in an explicit format (JSON, NDJSON or CSV summary)
with provenance. The consumer owns delivery and authorization of the export. Rules:
- context purpose ``export`` with destination ``user_export`` (or ``third_party`` if the source
  policy allows redistribution); each record's categories are authorized via the policy engine;
- precise location and extensions are excluded unless separately authorized;
- identity fields are never included; CSV cells are neutralized against formula injection;
- per-record failures are reported (partial export) instead of silently dropped.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Sequence
from enum import StrEnum
from typing import Any

from koras_health_connect.abstractions.contracts import (
    ContractModel,
    Destination,
    Operation,
    OperationOutcome,
    RequestContext,
)
from koras_health_connect.models.base import CanonicalRecord
from koras_health_connect.privacy.audit import AuditAction, AuditLogger
from koras_health_connect.privacy.engine import PolicyEngine
from koras_health_connect.privacy.isolation import assert_same_scope
from koras_health_connect.privacy.retention import RetentionEvaluator
from koras_health_connect.privacy.sensitive import disclosure_projection

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n", "\uff1d", "\uff0b", "\uff0d", "\uff20")


_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def csv_safe(value: object) -> str:
    """Neutralize spreadsheet formula injection.

    Control characters (CR, LF, tab, ...) are replaced with spaces so a value cannot start a new
    row or cell, then a leading formula prefix is defused with an apostrophe. Cells are also
    written fully quoted (``csv.QUOTE_ALL``).
    """
    text = _CONTROL.sub(" ", "" if value is None else str(value))
    stripped = text.lstrip(" ")
    if stripped.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def write_csv(rows: Sequence[dict[str, object]], columns: Sequence[str]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_ALL)
    writer.writerow([csv_safe(c) for c in columns])
    for row in rows:
        writer.writerow([csv_safe(row.get(c)) for c in columns])
    return buf.getvalue()


class ExportFormat(StrEnum):
    JSON = "json"
    NDJSON = "ndjson"
    CSV = "csv"


class ExportResult(ContractModel):
    format: ExportFormat
    content: str
    exported: int
    denied: int
    failed: int
    denied_reasons: tuple[str, ...] = ()


#: CSV summary columns (flat, value-bearing fields only; no identifiers or routes).
CSV_COLUMNS = (
    "record_type",
    "source_id",
    "source_record_id",
    "start_utc",
    "end_utc",
    "sport",
    "metric",
    "value",
    "unit",
    "distance_m",
    "elapsed_s",
)


def _csv_row(body: dict[str, Any]) -> dict[str, object]:
    interval = body.get("interval", {})
    value = body.get("value") or {}
    return {
        "record_type": body.get("record_type"),
        "source_id": body.get("provenance", {}).get("source_id"),
        "source_record_id": body.get("provenance", {}).get("source_record_id"),
        "start_utc": interval.get("start", {}).get("utc"),
        "end_utc": (interval.get("end") or {}).get("utc"),
        "sport": body.get("sport"),
        "metric": body.get("metric"),
        "value": value.get("value") if isinstance(value, dict) else None,
        "unit": value.get("unit") if isinstance(value, dict) else None,
        "distance_m": (body.get("distance") or {}).get("value"),
        "elapsed_s": (body.get("elapsed_time") or {}).get("value"),
    }


class Exporter:
    def __init__(
        self, engine: PolicyEngine, *, retention: RetentionEvaluator | None = None, audit: AuditLogger | None = None
    ) -> None:
        self._engine = engine
        self._retention = retention
        self._audit = audit

    def export(self, ctx: RequestContext, records: Sequence[CanonicalRecord], fmt: ExportFormat) -> ExportResult:
        bodies: list[dict[str, Any]] = []
        denied = failed = 0
        reasons: set[str] = set()
        for record in records:
            assert_same_scope(ctx, record.scope)
            if record.provenance.source_id != ctx.source_id:
                denied += 1
                reasons.add("source_mismatch")
                continue
            if self._retention is not None and self._retention.evaluate(record).expired:
                denied += 1
                reasons.add("retention_expired")
                continue
            primary = {getattr(record, "data_category", type(record).CATEGORY)}
            decision = self._engine.decide(ctx, Operation.EXPORT, primary)
            if not decision.allowed:
                denied += 1
                reasons.update(decision.reasons)
                continue
            allowed = set(primary)
            for cat in record.required_categories - allowed:
                if self._engine.decide(ctx, Operation.EXPORT, [cat]).allowed:
                    allowed.add(cat)
            policy = self._engine.policies.get(ctx.source_id)
            namespaces = policy.extension_namespaces if policy is not None else ()
            try:
                bodies.append(
                    disclosure_projection(
                        record,
                        allowed_categories=allowed,
                        allowed_extension_namespaces=namespaces,
                        # Redistribution to third parties carries attribution only, no record locators.
                        provenance_fields=("source_id",) if ctx.destination is Destination.THIRD_PARTY else None,
                    )
                )
            except Exception:  # noqa: BLE001 - report as failed, never partially leak
                failed += 1
        if fmt is ExportFormat.JSON:
            content = json.dumps({"format": "koras-hc-export", "version": "1.0", "records": bodies}, sort_keys=True)
        elif fmt is ExportFormat.NDJSON:
            content = "".join(json.dumps(b, sort_keys=True) + "\n" for b in bodies)
        else:
            content = write_csv([_csv_row(b) for b in bodies], CSV_COLUMNS)
        if self._audit is not None:
            self._audit.record(
                ctx,
                AuditAction.EXPORT,
                OperationOutcome.SUCCESS if bodies else OperationOutcome.DENIED,
                record_count=len(bodies),
                reasons=tuple(sorted(reasons))[:16],
            )
        return ExportResult(
            format=fmt,
            content=content,
            exported=len(bodies),
            denied=denied,
            failed=failed,
            denied_reasons=tuple(sorted(reasons))[:32],
        )
