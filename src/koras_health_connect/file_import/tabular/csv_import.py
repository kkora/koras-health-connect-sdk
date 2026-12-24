"""CSV import with explicit column mapping (HC-SDK-015).

CSV has no self-describing schema, so a ``ColumnMapping`` is mandatory: target record type,
delimiter, which column feeds which canonical field, its unit, and time zone handling. Ambiguous
input (duplicate headers, mapped columns missing, unknown target fields) rejects the whole file.
Row errors are deterministic (row number, column, code) and never echo cell values. Empty cells
and null tokens are MISSING, never zero. Cells are data only: nothing is evaluated.
"""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Iterator
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from koras_health_connect._version import __version__
from koras_health_connect.abstractions.contracts import ContractModel
from koras_health_connect.core.errors import ContractValidationError, HealthConnectError, LimitExceededError
from koras_health_connect.file_import.base import ImportContext, IssueSeverity
from koras_health_connect.models import (
    ActivityRecord,
    Aggregation,
    BodyMeasurement,
    BodyMetric,
    CanonicalRecord,
    MeasuredValue,
    ObservationKind,
    ScoreScale,
    TimeInterval,
    WellnessMetric,
    WellnessObservation,
    measure,
)
from koras_health_connect.models.provenance import TransformationStep
from koras_health_connect.normalization.sports import map_sport
from koras_health_connect.normalization.timezones import DstResolution, parse_timestamp
from koras_health_connect.normalization.units import resolve_unit
from koras_health_connect.privacy.isolation import scoped_record_id

STEP = TransformationStep(step="normalize.csv_mapping", component="file_import.tabular", component_version=__version__)
NULL_TOKENS = frozenset({"", "na", "n/a", "null", "none", "-", "nan"})

#: Mappable canonical numeric fields per record type.
NUMERIC_FIELDS: dict[str, frozenset[str]] = {
    "activity": frozenset(
        {
            "elapsed_time",
            "moving_time",
            "distance",
            "active_energy",
            "total_energy",
            "avg_heart_rate",
            "max_heart_rate",
            "avg_speed",
            "max_speed",
            "avg_power",
            "max_power",
            "avg_cadence",
            "total_ascent",
            "total_descent",
        }
    ),
    "wellness": frozenset({"value"}),
    "body": frozenset({"value"}),
}
TEXT_FIELDS: dict[str, frozenset[str]] = {
    "activity": frozenset({"sport", "sub_sport"}),
    "wellness": frozenset({"metric", "method"}),
    "body": frozenset({"metric", "method"}),
}


class ColumnSpec(ContractModel):
    column: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    unit: str | None = None

    @model_validator(mode="after")
    def _unit(self) -> ColumnSpec:
        if self.unit is not None:
            resolve_unit(self.unit)
        return self


class ColumnMapping(ContractModel):
    record_type: Literal["activity", "wellness", "body"]
    delimiter: Literal[",", ";", "\t", "|"] = ","
    id_column: str | None = None
    start_column: str
    end_column: str | None = None
    time_zone: Annotated[str, StringConstraints(max_length=64)] | None = None
    fields: dict[str, ColumnSpec] = Field(default_factory=dict, max_length=64)
    constant_metric: str | None = None
    kind: ObservationKind = ObservationKind.AGGREGATE
    aggregation: Aggregation = Aggregation.UNKNOWN
    #: Source score scale for score metrics (recovery, readiness, stress, training load).
    scale: ScoreScale | None = None
    #: Constant, value-free context for every row (e.g. {"window": "overnight"}).
    context: dict[
        Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,31}$")],
        Annotated[str, StringConstraints(max_length=128)],
    ] = Field(default_factory=dict, max_length=8)

    @model_validator(mode="after")
    def _targets(self) -> ColumnMapping:
        allowed = NUMERIC_FIELDS[self.record_type] | TEXT_FIELDS[self.record_type]
        unknown = set(self.fields) - allowed
        if unknown:
            raise ValueError("mapping targets unknown canonical fields")
        for name, spec in self.fields.items():
            if name in NUMERIC_FIELDS[self.record_type] and spec.unit is None:
                raise ValueError("numeric fields require an explicit unit")
        if self.record_type in ("wellness", "body") and "metric" not in self.fields and not self.constant_metric:
            raise ValueError("wellness/body mappings need a metric column or constant_metric")
        if self.record_type in ("wellness", "body") and "value" not in self.fields:
            raise ValueError("wellness/body mappings need a value column")
        single_metric = self.record_type == "wellness" and "metric" not in self.fields and bool(self.constant_metric)
        if (self.scale is not None or self.context) and not single_metric:
            # One vendor scale/context describes one metric: never stamp it on rows holding other metrics.
            raise ValueError("scale/context require a wellness mapping with constant_metric and no metric column")
        return self

    def columns(self) -> set[str]:
        cols = {self.start_column, *(s.column for s in self.fields.values())}
        if self.end_column:
            cols.add(self.end_column)
        if self.id_column:
            cols.add(self.id_column)
        return cols


class _RowBudget:
    """Characters/delimiters consumed since the csv reader last returned a row. Reset by the caller after
    every ``next(reader)`` (success or error), so the bound follows the reader's own row boundaries."""

    def __init__(self) -> None:
        self.chars = 0
        self.delims = 0

    def reset(self) -> None:
        self.chars = self.delims = 0


def _bounded_lines(text: str, delimiter: str, ic: ImportContext, budget: _RowBudget) -> Iterator[str]:
    max_delims = ic.limits.max_csv_columns * 4
    for n, line in enumerate(io.StringIO(text, newline="")):
        budget.chars += len(line)
        budget.delims += line.count(delimiter)
        if budget.chars > ic.limits.max_line_bytes or budget.delims > max_delims:
            raise LimitExceededError(details={"limit": "max_line_bytes_or_columns"})
        if n % 10_000 == 0:
            ic.deadline.check()
        yield line


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ContractValidationError("CSV must be UTF-8 encoded.", details={"check": "encoding"}) from exc


def parse_csv(ic: ImportContext, data: bytes, mapping: object) -> list[CanonicalRecord]:
    if not isinstance(mapping, ColumnMapping):
        raise ContractValidationError("CSV import requires an explicit ColumnMapping.", details={"check": "mapping"})
    text = _decode(data)
    budget = _RowBudget()
    reader = csv.reader(_bounded_lines(text, mapping.delimiter, ic, budget), delimiter=mapping.delimiter, strict=True)
    try:
        header = next(reader)
        budget.reset()
    except StopIteration as exc:
        raise ContractValidationError("CSV is empty.", details={"check": "header"}) from exc
    except csv.Error as exc:
        raise ContractValidationError("Malformed CSV header.", details={"check": "header"}) from exc
    header = [h.strip() for h in header]
    if len(header) > ic.limits.max_csv_columns:
        raise LimitExceededError(details={"limit": "max_csv_columns"})
    if len(set(header)) != len(header):
        raise ContractValidationError("Duplicate CSV header names (ambiguous schema).", details={"check": "header"})
    missing = mapping.columns() - set(header)
    if missing:
        raise ContractValidationError("Mapped columns not present in CSV.", details={"missing": len(missing)})
    index = {name: i for i, name in enumerate(header)}
    out: list[CanonicalRecord] = []
    row_no = 1
    while True:
        try:
            row = next(reader)
            budget.reset()
        except StopIteration:
            break
        except csv.Error:
            budget.reset()
            row_no += 1
            ic.issues.add("MALFORMED_ROW", f"row:{row_no}")
            continue
        row_no += 1
        ic.deadline.check()
        if not any(cell.strip() for cell in row):
            continue
        if len(row) != len(header):
            ic.issues.add("COLUMN_COUNT_MISMATCH", f"row:{row_no}")
            continue
        try:
            record = _row(ic, mapping, index, row, row_no)
        except _RowError as err:
            ic.issues.add(err.code, f"row:{row_no}/{err.column[:32]}")
            continue
        except HealthConnectError:
            ic.issues.add("ROW_INVALID", f"row:{row_no}")
            continue
        except ValueError:
            ic.issues.add("ROW_INVALID", f"row:{row_no}")
            continue
        out.append(record)
        ic.count_record()
    if row_no == 1:
        ic.issues.add("NO_DATA_ROWS", "csv", IssueSeverity.WARNING)
    return out


class _RowError(Exception):
    def __init__(self, code: str, column: str) -> None:
        super().__init__(code)
        self.code = code
        self.column = column


def _cell(row: list[str], index: dict[str, int], column: str) -> str | None:
    raw = row[index[column]].strip()
    return None if raw.lower() in NULL_TOKENS else raw


def _number(row: list[str], index: dict[str, int], spec: ColumnSpec) -> MeasuredValue:
    raw = _cell(row, index, spec.column)
    if raw is None:
        return MeasuredValue.missing()
    try:
        value = float(raw)
    except ValueError as exc:
        raise _RowError("NOT_A_NUMBER", spec.column) from exc
    if not math.isfinite(value):
        raise _RowError("NOT_A_NUMBER", spec.column)
    assert spec.unit is not None
    return measure(value, spec.unit)


def _row(ic: ImportContext, m: ColumnMapping, index: dict[str, int], row: list[str], row_no: int) -> CanonicalRecord:
    raw_start = _cell(row, index, m.start_column)
    if raw_start is None:
        raise _RowError("MISSING_START_TIME", m.start_column)
    try:
        start = parse_timestamp(raw_start, zone=m.time_zone, dst=DstResolution.REJECT)
        end = None
        if m.end_column and (raw_end := _cell(row, index, m.end_column)):
            end = parse_timestamp(raw_end, zone=m.time_zone, dst=DstResolution.REJECT)
    except HealthConnectError as exc:
        raise _RowError("INVALID_TIME", m.start_column) from exc
    if end is not None and end.utc < start.utc:
        raise _RowError("END_BEFORE_START", m.end_column or "")
    source_id_cell = _cell(row, index, m.id_column) if m.id_column else None
    if m.id_column and source_id_cell is None:
        raise _RowError("MISSING_ID", m.id_column)
    locator = f"row:{row_no}"
    # With an ID column, identity is the stable source ID; otherwise file fingerprint + row.
    # Record type is part of the identity so a body row and a wellness row with the same ID never collide.
    sid = (
        f"{m.record_type}:{source_id_cell[:100]}"
        if source_id_cell
        else ic.source_record_id(f"{m.record_type}/{locator}")
    )
    rid = scoped_record_id(ic.ctx.scope, ic.ctx.source_id, sid)
    common = {
        "record_id": rid,
        "scope": ic.ctx.scope,
        "provenance": ic.provenance(locator, STEP, source_record_id=sid),
        "interval": TimeInterval(start=start, end=end),
    }
    numbers = {
        name: _number(row, index, spec) for name, spec in m.fields.items() if name in NUMERIC_FIELDS[m.record_type]
    }
    texts = {
        name: _cell(row, index, spec.column) for name, spec in m.fields.items() if name in TEXT_FIELDS[m.record_type]
    }
    if m.record_type == "activity":
        sport, sub = map_sport("csv", texts.get("sport"), texts.get("sub_sport"))
        return ActivityRecord(**common, sport=sport, source_sport=texts.get("sport"), sub_sport=sub, **numbers)
    metric_label = texts.get("metric") or m.constant_metric or ""
    if m.record_type == "wellness":
        try:
            metric = WellnessMetric(metric_label)
        except ValueError:
            metric = WellnessMetric.OTHER
        return WellnessObservation(
            **common,
            metric=metric,
            source_metric_name=metric_label,
            kind=m.kind,
            aggregation=m.aggregation,
            value=numbers["value"],
            method=texts.get("method"),
            scale=m.scale,
            context=dict(m.context),
        )
    try:
        bmetric = BodyMetric(metric_label)
    except ValueError:
        bmetric = BodyMetric.OTHER
    return BodyMeasurement(
        **common, metric=bmetric, source_metric_name=metric_label, value=numbers["value"], method=texts.get("method")
    )
