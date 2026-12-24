import csv
import io
import json

import pytest
from tests.support.factories import ctx, grant, make_engine
from tests.support.records import envelope

from koras_health_connect.abstractions.contracts import Destination, Purpose
from koras_health_connect.models.activity import ActivityRecord, SportType
from koras_health_connect.models.base import ProviderMetric
from koras_health_connect.models.values import measure
from koras_health_connect.models.workout import TrackPoint, WorkoutRecord
from koras_health_connect.privacy.portability import Exporter, ExportFormat, csv_safe
from koras_health_connect.privacy.source_policy import PolicyRegistry

pytestmark = pytest.mark.feature("HC-SDK-081")
EXP = {"purpose": Purpose.EXPORT, "destination": Destination.USER_EXPORT}


def records():
    a = ActivityRecord(
        **envelope(
            "a",
            sport=SportType.RUNNING,
            source_sport='=HYPERLINK("http://x")',
            distance=measure(5, "km"),
            extensions=(ProviderMetric(namespace="synthetic.effort_label", text_value="+cmd"),),
        )
    )
    w = WorkoutRecord(**envelope("w"), activity_id=a.record_id, route=(TrackPoint(latitude=33.333333, longitude=4.0),))
    return [a, w]


@pytest.mark.parametrize("fmt", list(ExportFormat))
def test_export_formats_include_provenance_and_exclude_identity(fmt):
    engine, *_ = make_engine(grant())
    r = Exporter(engine).export(ctx(**EXP), records(), fmt)
    assert r.exported == 2 and r.denied == 0
    assert "tenant-a" not in r.content and "subject-1" not in r.content
    if fmt is ExportFormat.JSON:
        body = json.loads(r.content)
        assert body["records"][0]["provenance"]["source_record_id"] == "a"


def test_location_excluded_without_consent_category():
    from koras_health_connect.abstractions.contracts import DataCategory

    engine, *_ = make_engine(
        grant(categories=[DataCategory.ACTIVITY, DataCategory.WORKOUT, DataCategory.PROVIDER_EXTENSION])
    )
    r = Exporter(engine).export(ctx(**EXP), records(), ExportFormat.JSON)
    assert "33.333333" not in r.content


def test_csv_injection_neutralized():
    engine, *_ = make_engine(grant())
    r = Exporter(engine).export(ctx(**EXP), records(), ExportFormat.CSV)
    rows = list(csv.reader(io.StringIO(r.content)))
    sport_col = rows[0].index("sport")
    assert rows[1][sport_col] == "running"
    for row in rows[1:]:
        for cell in row:
            assert not cell.startswith(("=", "+", "-", "@"))
    assert csv_safe("=1+1") == "'=1+1" and csv_safe("  @x") == "'  @x" and csv_safe(5) == "5" and csv_safe(None) == ""
    assert csv_safe("-12.5").startswith("'")


def test_denied_policy_matrix_and_partial_reporting():
    reg = PolicyRegistry()
    reg.restrict("synthetic", export_allowed=False)
    engine, *_ = make_engine(grant(), registry=reg)
    r = Exporter(engine).export(ctx(**EXP), records(), ExportFormat.JSON)
    assert r.exported == 0 and r.denied == 2 and "export_not_allowed" in r.denied_reasons
    engine2, *_ = make_engine(grant())
    gpx = ActivityRecord(**envelope("g", source="file.gpx"))
    r2 = Exporter(engine2).export(ctx(**EXP), [gpx, *records()], ExportFormat.NDJSON)
    assert r2.exported == 2 and r2.denied == 1 and len(r2.content.strip().splitlines()) == 2


def test_round_trip_of_json_export_values():
    engine, *_ = make_engine(grant())
    body = json.loads(Exporter(engine).export(ctx(**EXP), records()[:1], ExportFormat.JSON).content)
    rec = body["records"][0]
    assert rec["distance"]["value"] == 5000.0 and rec["distance"]["original_unit"] == "km"
    assert rec["extensions"][0]["namespace"] == "synthetic.effort_label"


def test_csv_control_characters_and_full_quoting():
    from koras_health_connect.privacy.portability import write_csv

    out = write_csv([{"a": "ok\r\n=EVIL()", "b": "\t+cmd"}], ["a", "b"])
    lines = out.strip().split("\n")
    assert len(lines) == 2 and all(cell.startswith('"') for cell in lines[1].split(","))
    assert "'" in lines[1].split(",")[1]
