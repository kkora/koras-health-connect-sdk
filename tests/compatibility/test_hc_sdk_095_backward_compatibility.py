import json
import subprocess
import sys
from pathlib import Path

import jsonschema
import pytest

from koras_health_connect import SCHEMA_VERSION, parse_record
from koras_health_connect.core.versioning import is_schema_readable

pytestmark = pytest.mark.feature("HC-SDK-095")
ROOT = Path(__file__).resolve().parents[2]
FIXTURES = sorted((ROOT / "tests" / "compatibility" / "fixtures").glob("v*/*.json"))


def run(script, *args):
    return subprocess.run(
        [sys.executable, str(ROOT / "tooling" / script), *args], capture_output=True, text=True, check=False
    )


def test_schema_snapshots_current():
    proc = run("export_schemas.py", "--check")
    assert proc.returncode == 0, proc.stdout


def test_public_api_snapshot_has_no_removals():
    proc = run("api_snapshot.py", "--check")
    assert proc.returncode == 0, proc.stdout


def test_snapshot_detects_breaking_removal():
    sys.path.insert(0, str(ROOT / "tooling"))
    try:
        import api_snapshot
    finally:
        sys.path.pop(0)
    old = json.loads((ROOT / "tests" / "compatibility" / "api_snapshot.json").read_text(encoding="utf-8"))
    new = {k: dict(v) for k, v in old.items()}
    new.pop("HealthConnect")
    new["ActivityRecord"] = {
        **new["ActivityRecord"],
        "fields": [f for f in new["ActivityRecord"]["fields"] if f != "distance"],
    }
    problems = api_snapshot.removed(old, new)
    assert "HealthConnect (removed)" in problems and "ActivityRecord.distance (fields)" in problems
    additive = {**old, "NewThing": {"kind": "class"}}
    assert api_snapshot.removed(old, additive) == []


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda p: f"{p.parent.name}/{p.stem}")
def test_previous_version_records_still_parse_and_validate(fixture):
    data = json.loads(fixture.read_text(encoding="utf-8"))
    assert is_schema_readable(data["schema_version"])
    record = parse_record(data)
    assert record.to_json_dict() == data  # lossless round trip
    schema_name = {
        "activity": "activity-record",
        "workout": "workout-record",
        "wellness": "wellness-observation",
        "sleep": "sleep-session",
        "body": "body-measurement",
    }[data["record_type"]]
    schema = json.loads((ROOT / "schemas" / "v1" / f"{schema_name}.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(data)


def test_fixture_set_covers_every_record_type():
    assert {p.stem for p in FIXTURES} >= {"activity", "workout", "wellness", "sleep", "body"}


def test_future_minor_or_major_schema_versions_refused():
    data = json.loads(FIXTURES[0].read_text(encoding="utf-8"))
    assert not is_schema_readable("2.0.0") and not is_schema_readable("1.99.0")
    data["schema_version"] = "2.0.0"
    with pytest.raises(Exception):
        parse_record(data)
    assert SCHEMA_VERSION.startswith("1.")


def test_unknown_fields_rejected_for_forward_safety():
    data = json.loads(FIXTURES[0].read_text(encoding="utf-8"))
    data["field_from_the_future"] = 1
    with pytest.raises(Exception):
        parse_record(data)
