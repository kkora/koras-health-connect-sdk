"""Shared offline import infrastructure (HC-SDK-012..015, ADR-007).

- Input is bytes, or a path confined to a caller-provided root directory (resolved, symlink-safe).
- The size limit is enforced before reading the whole file.
- Format is sniffed from content, never trusted from the file extension.
- A cooperative deadline bounds parse time; record/element counts are bounded.
- Importers never open network connections.
"""

from __future__ import annotations

import time
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import Field, StringConstraints

from koras_health_connect._version import __version__
from koras_health_connect.abstractions.contracts import ContractModel, RequestContext
from koras_health_connect.core.config import FileLimits
from koras_health_connect.core.errors import ContractValidationError, LimitExceededError, UnsupportedFormatError
from koras_health_connect.models import AnyRecord, Provenance
from koras_health_connect.models.provenance import TransformationStep, file_fingerprint
from koras_health_connect.models.values import Instant


class ImportFormat(StrEnum):
    FIT = "fit"
    GPX = "gpx"
    TCX = "tcx"
    CSV = "csv"
    JSON = "json"


class IssueSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class ImportIssue(ContractModel):
    """A value-free, deterministic import finding (code + location such as ``row:12``)."""

    code: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{2,63}$")]
    location: Annotated[str, StringConstraints(max_length=64)] = ""
    severity: IssueSeverity = IssueSeverity.ERROR


class ImportResult(ContractModel):
    format: ImportFormat
    file_fingerprint: str
    records: tuple[AnyRecord, ...] = ()
    issues: tuple[ImportIssue, ...] = Field(default=(), max_length=1000)
    rejected: int = 0

    @property
    def ok(self) -> bool:
        return bool(self.records) and not any(
            i.severity is IssueSeverity.ERROR and i.location == "" for i in self.issues
        )


class IssueLog:
    MAX = 1000

    def __init__(self) -> None:
        self.issues: list[ImportIssue] = []
        self.dropped = 0

    def add(self, code: str, location: str = "", severity: IssueSeverity = IssueSeverity.ERROR) -> None:
        if len(self.issues) < self.MAX - 1:
            self.issues.append(ImportIssue(code=code, location=location[:64], severity=severity))
        else:
            self.dropped += 1

    def final(self) -> tuple[ImportIssue, ...]:
        out = list(self.issues)
        if self.dropped:
            out.append(ImportIssue(code="ISSUES_TRUNCATED", severity=IssueSeverity.WARNING))
        return tuple(out)


class Deadline:
    """Cooperative wall-clock bound checked between records (limitation L-07)."""

    def __init__(self, seconds: float) -> None:
        self._end = time.monotonic() + seconds

    def check(self) -> None:
        if time.monotonic() > self._end:
            raise LimitExceededError("Parse time limit exceeded.", details={"limit": "max_parse_seconds"})


def read_input(
    *, data: bytes | None = None, path: str | Path | None = None, root: str | Path | None = None, limits: FileLimits
) -> bytes:
    """Return file bytes from memory or from a path confined to ``root``; enforce the size limit."""
    if (data is None) == (path is None):
        raise ContractValidationError("Provide exactly one of data or path.")
    if data is not None:
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise ContractValidationError("File data must be bytes.")
        if len(data) > limits.max_bytes:
            raise LimitExceededError(details={"limit": "max_bytes"})
        return bytes(data)
    if root is None:
        raise ContractValidationError("A root directory is required when importing from a path.")
    try:
        root_path = Path(root).resolve(strict=True)
        candidate = (root_path / Path(str(path))).resolve(strict=True)
        if not candidate.is_relative_to(root_path) or not candidate.is_file():
            raise ContractValidationError("Path is outside the permitted import root.")
        if candidate.stat().st_size > limits.max_bytes:
            raise LimitExceededError(details={"limit": "max_bytes"})
        with candidate.open("rb") as fh:
            blob = fh.read(limits.max_bytes + 1)
    except OSError as exc:  # never echo the filesystem path
        raise ContractValidationError("File is not accessible.", details={"check": "path"}) from exc
    if len(blob) > limits.max_bytes:
        raise LimitExceededError(details={"limit": "max_bytes"})
    return blob


def sniff_format(data: bytes) -> ImportFormat:
    if len(data) >= 12 and data[0] in (12, 14) and data[8:12] == b".FIT":
        return ImportFormat.FIT
    head = data[:4096].lstrip(b"\xef\xbb\xbf").lstrip()
    if head.startswith(b"<"):
        low = head.lower()
        if b"<gpx" in low:
            return ImportFormat.GPX
        if b"<trainingcenterdatabase" in low:
            return ImportFormat.TCX
        raise UnsupportedFormatError()
    if head.startswith((b"{", b"[")):
        return ImportFormat.JSON
    try:
        sample = head[:4096].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UnsupportedFormatError() from exc
    if sample and any(d in sample.split("\n", 1)[0] for d in (",", ";", "\t")):
        return ImportFormat.CSV
    raise UnsupportedFormatError()


class ImportContext:
    """Per-file context: request scope, limits, fingerprint and provenance factory."""

    def __init__(
        self,
        ctx: RequestContext,
        data: bytes,
        fmt: ImportFormat,
        limits: FileLimits,
        ingested_at: Instant | None = None,
    ) -> None:
        from datetime import UTC, datetime

        self.ctx = ctx
        self.format = fmt
        self.limits = limits
        self.fingerprint = file_fingerprint(data)
        self.ingested_at = ingested_at.utc if ingested_at else datetime.now(UTC)
        self.deadline = Deadline(limits.max_parse_seconds)
        self.issues = IssueLog()
        self.records_emitted = 0

    def source_record_id(self, locator: str) -> str:
        return f"{self.fingerprint[7:39]}:{locator}"

    def provenance(self, locator: str, *steps: TransformationStep, source_record_id: str | None = None) -> Provenance:
        return Provenance(
            source_id=self.ctx.source_id,
            source_namespace=self.ctx.source_id,
            source_record_id=source_record_id or self.source_record_id(locator),
            adapter_id=f"importer.{self.format.value}",
            adapter_version=__version__,
            sdk_version=__version__,
            ingested_at=self.ingested_at,
            file_fingerprint=self.fingerprint,
            record_locator=locator[:128],
            lineage=(
                TransformationStep(
                    step=f"parse.{self.format.value}", component="file_import", component_version=__version__
                ),
                *steps,
            ),
        )

    def count_record(self) -> None:
        self.records_emitted += 1
        if self.records_emitted > self.limits.max_records:
            raise LimitExceededError(details={"limit": "max_records"})
        self.deadline.check()
