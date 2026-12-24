"""File import entry point (HC-SDK-012..015).

``import_file`` sniffs the format, enforces limits, dispatches to the format parser and runs
quality validation. It is a pure parse step bound to a request context: authorization,
persistence and checkpointing happen in the synchronization layer (HC-SDK-051/055).
"""

from __future__ import annotations

from pathlib import Path

from koras_health_connect.abstractions.contracts import RequestContext
from koras_health_connect.core.config import FileLimits
from koras_health_connect.core.errors import ContractValidationError, HealthConnectError, UnsupportedFormatError
from koras_health_connect.file_import.base import (
    ImportContext,
    ImportFormat,
    ImportResult,
    IssueSeverity,
    read_input,
    sniff_format,
)
from koras_health_connect.models import ActivityRecord, CanonicalRecord
from koras_health_connect.models.base import QualityStatus
from koras_health_connect.models.values import Instant
from koras_health_connect.normalization.quality import apply_quality, sanitize_samples

#: Source IDs per format. GPX, TCX, CSV and JSON ship APPROVED_OFFLINE policies;
#: `file.fit` is DISABLED (licence pending).
SOURCE_FOR_FORMAT = {fmt: f"file.{fmt.value}" for fmt in ImportFormat}


def import_file(
    ctx: RequestContext,
    *,
    data: bytes | None = None,
    path: str | Path | None = None,
    root: str | Path | None = None,
    limits: FileLimits | None = None,
    mapping: object | None = None,
    ingested_at: Instant | None = None,
) -> ImportResult:
    limits = limits or FileLimits()
    blob = read_input(data=data, path=path, root=root, limits=limits)
    fmt = sniff_format(blob)
    if ctx.source_id != SOURCE_FOR_FORMAT[fmt]:
        raise ContractValidationError(
            "Context source does not match the detected file format.", details={"detected": fmt.value}
        )
    ic = ImportContext(ctx, blob, fmt, limits, ingested_at)
    records: list[CanonicalRecord]
    try:
        if fmt is ImportFormat.FIT:
            # FIT files are recognised but not decoded: redistribution rights for a FIT implementation are
            # unresolved (FIT Protocol License Agreement; see docs/implementation/fit-licensing.md, L-04).
            raise UnsupportedFormatError(
                "FIT import is not available in this distribution.", details={"reason": "fit_licence_pending"}
            )
        if fmt is ImportFormat.GPX:
            from koras_health_connect.file_import.gpx.parser import parse_gpx

            records = parse_gpx(ic, blob)
        elif fmt is ImportFormat.TCX:
            from koras_health_connect.file_import.tcx.parser import parse_tcx

            records = parse_tcx(ic, blob)
        elif fmt is ImportFormat.CSV:
            from koras_health_connect.file_import.tabular.csv_import import parse_csv

            records = parse_csv(ic, blob, mapping)
        elif fmt is ImportFormat.JSON:
            from koras_health_connect.file_import.tabular.json_import import parse_json

            records = parse_json(ic, blob)
        else:  # pragma: no cover - exhaustive
            raise UnsupportedFormatError()
    except HealthConnectError:
        raise
    except (ValueError, ArithmeticError, OSError) as exc:
        # Safety net: malformed content must surface as a typed, value-free error (pydantic errors embed values).
        raise ContractValidationError("File content could not be interpreted.", details={"check": "content"}) from exc
    accepted: list[CanonicalRecord] = []
    rejected = 0
    for index, raw in enumerate(records):
        if index % 100 == 0:
            ic.deadline.check()
        cleaned, removed = sanitize_samples(raw)
        if removed:
            ic.issues.add("SAMPLE_VALUES_REMOVED", f"record:{index}", IssueSeverity.WARNING)
        checked = apply_quality(cleaned)
        if checked.quality.status is QualityStatus.INVALID:
            rejected += 1
            # Location is positional only: never echo source record identifiers.
            ic.issues.add("RECORD_FAILED_QUALITY", f"record:{index}", IssueSeverity.ERROR)
            continue
        accepted.append(checked)
    # An activity must not reference a workout that was rejected.
    rejected_ids = {r.record_id for r in records} - {r.record_id for r in accepted}
    if rejected_ids:
        accepted = [
            r.validated_copy(workout_id=None) if isinstance(r, ActivityRecord) and r.workout_id in rejected_ids else r
            for r in accepted
        ]
    return ImportResult(
        format=fmt,
        file_fingerprint=ic.fingerprint,
        records=tuple(accepted),
        issues=ic.issues.final(),
        rejected=rejected,
    )


__all__ = ["SOURCE_FOR_FORMAT", "HealthConnectError", "ImportFormat", "ImportResult", "import_file"]
