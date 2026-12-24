"""Versioned JSON import (HC-SDK-015).

Accepted document::

    {"format": "koras-hc-import", "version": "1.0",
     "records": [{"source_record_id": "...", "record": { canonical fields without envelope }}]}

``record`` is a canonical record body (``record_type``, ``interval`` and type fields). The SDK
assigns ``scope``, ``record_id`` and ``provenance`` itself; caller-supplied envelope fields or
quality reports are rejected. Nesting depth is checked on the raw bytes before parsing, and each
item is validated independently (item errors are deterministic and value-free).
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from koras_health_connect._version import __version__
from koras_health_connect.core.errors import ContractValidationError, LimitExceededError
from koras_health_connect.file_import.base import ImportContext, IssueSeverity
from koras_health_connect.models import RECORD_TYPES, CanonicalRecord
from koras_health_connect.models.provenance import TransformationStep
from koras_health_connect.privacy.isolation import scoped_record_id

FORMAT_NAME = "koras-hc-import"
SUPPORTED_VERSIONS = frozenset({"1.0"})
ENVELOPE_FIELDS = frozenset({"scope", "record_id", "provenance", "quality", "schema_version"})
STEP = TransformationStep(step="validate.json_import", component="file_import.tabular", component_version=__version__)


def max_depth(data: bytes, limit: int) -> int:
    """Nesting depth of JSON text, scanning bytes outside strings; stops early past ``limit``."""
    depth = deepest = 0
    in_string = escaped = False
    for b in data:
        if in_string:
            if escaped:
                escaped = False
            elif b == 0x5C:  # backslash
                escaped = True
            elif b == 0x22:
                in_string = False
            continue
        if b == 0x22:
            in_string = True
        elif b in (0x7B, 0x5B):
            depth += 1
            if depth > deepest:
                deepest = depth
                if deepest > limit:
                    return deepest
        elif b in (0x7D, 0x5D):
            depth -= 1
    return deepest


def _reject_constants(value: str) -> Any:
    raise ValueError("non-finite numbers are not allowed")


def parse_json(ic: ImportContext, data: bytes) -> list[CanonicalRecord]:
    if max_depth(data, ic.limits.max_json_depth) > ic.limits.max_json_depth:
        raise LimitExceededError(details={"limit": "max_json_depth"})
    try:
        doc = json.loads(data.decode("utf-8-sig"), parse_constant=_reject_constants)
    except (UnicodeDecodeError, ValueError) as exc:
        raise ContractValidationError("Malformed JSON.", details={"check": "json_syntax"}) from exc
    if not isinstance(doc, dict) or doc.get("format") != FORMAT_NAME:
        raise ContractValidationError("Unrecognized JSON import format.", code="HC-VAL-003")
    if doc.get("version") not in SUPPORTED_VERSIONS:
        raise ContractValidationError("Unsupported JSON import version.", code="HC-VAL-003")
    items = doc.get("records")
    if not isinstance(items, list):
        raise ContractValidationError("JSON import requires a records array.", details={"check": "records"})
    if len(items) > ic.limits.max_records:
        raise LimitExceededError(details={"limit": "max_records"})
    out: list[CanonicalRecord] = []
    seen: set[str] = set()
    for i, item in enumerate(items):
        ic.deadline.check()
        loc = f"item:{i}"
        if not isinstance(item, dict) or not isinstance(item.get("record"), dict):
            ic.issues.add("ITEM_NOT_AN_OBJECT", loc)
            continue
        sid = item.get("source_record_id")
        if not isinstance(sid, str) or not 0 < len(sid) <= 128:
            ic.issues.add("MISSING_SOURCE_RECORD_ID", loc)
            continue
        if sid in seen:
            ic.issues.add("DUPLICATE_SOURCE_RECORD_ID", loc)
            continue
        body = item["record"]
        if ENVELOPE_FIELDS & set(body):
            ic.issues.add("ENVELOPE_FIELDS_NOT_ALLOWED", loc)
            continue
        cls = RECORD_TYPES.get(str(body.get("record_type")))
        if cls is None:
            ic.issues.add("UNKNOWN_RECORD_TYPE", loc)
            continue
        locator = f"id:{sid}"
        try:
            record = cls.model_validate(
                {
                    **body,
                    # Identity comes from the stable source record ID, so re-exported files deduplicate.
                    "record_id": scoped_record_id(ic.ctx.scope, ic.ctx.source_id, f"{cls.RECORD_TYPE}:{sid}"),
                    "scope": ic.ctx.scope,
                    "provenance": ic.provenance(locator, STEP, source_record_id=f"{cls.RECORD_TYPE}:{sid}"),
                }
            )
        except ValidationError:
            ic.issues.add("ITEM_FAILED_SCHEMA", loc)
            continue
        seen.add(sid)
        out.append(record)
        ic.count_record()
    if not items:
        ic.issues.add("NO_RECORDS", "json", IssueSeverity.WARNING)
    return out
