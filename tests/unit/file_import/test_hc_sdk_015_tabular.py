import json

import pytest
from pydantic import ValidationError

from koras_health_connect.core.config import FileLimits
from koras_health_connect.core.errors import ContractValidationError, LimitExceededError, UnitError
from koras_health_connect.file_import import import_file
from koras_health_connect.file_import.tabular import ColumnMapping, ColumnSpec
from koras_health_connect.file_import.tabular.json_import import max_depth
from koras_health_connect.models import ActivityRecord, SportType, ValueStatus, WellnessObservation
from tests.support.factories import ctx

pytestmark = pytest.mark.feature("HC-SDK-015")
CSV = ctx(source="file.csv")
JSN = ctx(source="file.json")
ACT_MAP = ColumnMapping(
    record_type="activity",
    id_column="id",
    start_column="start",
    end_column="end",
    fields={
        "sport": ColumnSpec(column="type"),
        "distance": ColumnSpec(column="dist_mi", unit="mi"),
        "avg_heart_rate": ColumnSpec(column="hr", unit="bpm"),
    },
)
ROWS = (
    "id,start,end,type,dist_mi,hr\n"
    "a1,2026-03-01T07:00:00Z,2026-03-01T07:30:00Z,Run,3.1,150\n"
    "a2,2026-03-02T07:00:00Z,2026-03-02T08:00:00Z,walk,,NA\n"
)


def test_explicit_mapping_units_and_nulls():
    r = import_file(CSV, data=ROWS.encode(), mapping=ACT_MAP)
    a1, a2 = r.records
    assert isinstance(a1, ActivityRecord) and a1.sport is SportType.RUNNING
    assert round(a1.distance.value, 2) == 4988.97 and a1.distance.original_unit == "mi"
    assert a2.sport is SportType.WALKING and a2.distance.status is ValueStatus.MISSING
    assert a2.avg_heart_rate.status is ValueStatus.MISSING and a1.provenance.source_record_id == "activity:a1"


def test_mapping_required_and_validated():
    with pytest.raises(ContractValidationError):
        import_file(CSV, data=ROWS.encode())
    with pytest.raises(ValidationError):
        ColumnMapping(record_type="activity", start_column="s", fields={"distance": ColumnSpec(column="d")})
    with pytest.raises(ValidationError):
        ColumnMapping(record_type="activity", start_column="s", fields={"route": ColumnSpec(column="r")})
    with pytest.raises(UnitError):
        ColumnSpec(column="d", unit="furlongs")


@pytest.mark.parametrize(
    ("data", "check"),
    [(b"id,start,start\n1,2,3\n", "header"), (b"\xff\xfe\x00b", "encoding"), (b"id,start,end\n", None)],
)
def test_ambiguous_schema_encoding_and_missing_columns(data, check):
    with pytest.raises(ContractValidationError):
        import_file(CSV, data=data, mapping=ACT_MAP)


def test_row_errors_deterministic_and_value_free():
    data = (
        ROWS
        + "a3,not-a-time,,Run,1,1\na4,2026-03-03T07:00:00Z,,Run,lots,1\na5,2026-03-03T07:00:00Z\n,2026-03-04T07:00:00Z,,Run,1,1\n"
    )
    r1 = import_file(CSV, data=data.encode(), mapping=ACT_MAP)
    r2 = import_file(CSV, data=data.encode(), mapping=ACT_MAP)
    assert r1.issues == r2.issues and len(r1.records) == 2
    codes = [(i.code, i.location) for i in r1.issues]
    assert ("INVALID_TIME", "row:4/start") in codes and ("NOT_A_NUMBER", "row:5/dist_mi") in codes
    assert ("COLUMN_COUNT_MISMATCH", "row:6") in codes and ("MISSING_ID", "row:7/id") in codes
    assert "lots" not in json.dumps([i.to_json_dict() for i in r1.issues])


def test_delimiter_bom_and_wellness_constant_metric():
    m = ColumnMapping(
        record_type="wellness",
        delimiter=";",
        start_column="day",
        end_column="day_end",
        constant_metric="steps",
        fields={"value": ColumnSpec(column="steps", unit="count")},
    )
    data = "\ufeffday;day_end;steps\n2026-03-01T00:00:00Z;2026-03-02T00:00:00Z;12034\n".encode()
    (o,) = import_file(CSV, data=data, mapping=m).records
    assert isinstance(o, WellnessObservation) and o.metric.value == "steps" and o.value.value == 12034


def test_formula_cells_are_data_only():
    data = b'id,start,end,type,dist_mi,hr\nf1,2026-03-01T07:00:00Z,,"=HYPERLINK(""x"")",1,150\n'
    (a,) = import_file(CSV, data=data, mapping=ACT_MAP).records
    assert a.sport is SportType.OTHER and a.source_sport.startswith("=")  # stored as inert text


def test_csv_limits():
    with pytest.raises(LimitExceededError):
        import_file(CSV, data=ROWS.encode(), mapping=ACT_MAP, limits=FileLimits(max_records=1))
    wide = ",".join(f"c{i}" for i in range(300)) + "\n"
    with pytest.raises(LimitExceededError):
        import_file(CSV, data=("id,start," + wide).encode(), mapping=ACT_MAP, limits=FileLimits(max_csv_columns=256))


def doc(records, **kw):
    return json.dumps({"format": "koras-hc-import", "version": "1.0", "records": records, **kw}).encode()


ITEM = {
    "source_record_id": "w-1",
    "record": {
        "record_type": "wellness",
        "metric": "resting_heart_rate",
        "kind": "aggregate",
        "aggregation": "minimum",
        "interval": {
            "start": {"utc": "2026-03-01T00:00:00Z", "zone_status": "utc_reported"},
            "end": {"utc": "2026-03-02T00:00:00Z", "zone_status": "utc_reported"},
        },
        "value": {"status": "present", "value": 52, "unit": "bpm"},
    },
}


def test_json_canonical_import_validates_and_assigns_envelope():
    r = import_file(JSN, data=doc([ITEM]))
    (o,) = r.records
    assert o.scope.tenant_id == "tenant-a" and o.provenance.source_record_id == "wellness:w-1"
    again = import_file(JSN, data=doc([ITEM], note="different file bytes"))
    assert again.records[0].record_id == o.record_id


@pytest.mark.parametrize(
    ("items", "code"),
    [
        ([{"record": ITEM["record"]}], "MISSING_SOURCE_RECORD_ID"),
        (
            [{**ITEM, "record": {**ITEM["record"], "scope": {"tenant_id": "x", "subject_id": "y"}}}],
            "ENVELOPE_FIELDS_NOT_ALLOWED",
        ),
        ([{**ITEM, "record": {**ITEM["record"], "record_type": "nope"}}], "UNKNOWN_RECORD_TYPE"),
        ([{**ITEM, "record": {**ITEM["record"], "value": {"status": "present"}}}], "ITEM_FAILED_SCHEMA"),
        ([ITEM, ITEM], "DUPLICATE_SOURCE_RECORD_ID"),
        (["x"], "ITEM_NOT_AN_OBJECT"),
    ],
)
def test_json_item_errors(items, code):
    assert code in {i.code for i in import_file(JSN, data=doc(items)).issues}


@pytest.mark.parametrize(
    "bad",
    [
        b'{"format": "other", "version": "1.0", "records": []}',
        b'{"format": "koras-hc-import", "version": "9.9", "records": []}',
        b'{"format": "koras-hc-import", "version": "1.0", "records": [NaN]}',
        b"{broken",
    ],
)
def test_json_malformed_or_unsupported(bad):
    with pytest.raises(ContractValidationError):
        import_file(JSN, data=bad)


def test_json_depth_and_size_limits():
    deep = b'{"format":"koras-hc-import","version":"1.0","records":[' + b"[" * 100 + b"]" * 100 + b"]}"
    with pytest.raises(LimitExceededError):
        import_file(JSN, data=deep)
    assert max_depth(b'{"a":"[[[[["}', 3) == 1
    with pytest.raises(LimitExceededError):
        import_file(JSN, data=doc([ITEM] * 3), limits=FileLimits(max_records=2))
