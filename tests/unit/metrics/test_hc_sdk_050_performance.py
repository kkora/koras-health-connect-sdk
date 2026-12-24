import json

import pytest
from pydantic import ValidationError

from koras_health_connect.file_import import import_file
from koras_health_connect.models import ActivityRecord, PerformanceRecord, measure, parse_record
from koras_health_connect.models.performance import PerformanceKind, TimingStatus
from tests.support.factories import ctx
from tests.support.records import envelope
from tests.unit.metrics.w3_helpers import codes, status

pytestmark = pytest.mark.feature("HC-SDK-050")


def result(**kw):
    base = {
        "kind": PerformanceKind.RACE_RESULT,
        "distance_category": "half_marathon",
        "distance": measure(13.1094, "mi"),
        "elapsed_time": measure(5650, "s"),
        "timing_status": TimingStatus.OFFICIAL,
        "event_name": "Synthetic City Half",
    }
    base.update(kw)
    return PerformanceRecord(**envelope("r"), **base)


def test_race_result_preserved_with_category_time_and_provenance():
    r = result()
    assert status(r) == "valid" and r.provenance.source_id == "synthetic" and parse_record(r.to_json_dict()) == r


def test_disputed_missing_timing_explicit_and_invalid_duration_rejected():
    assert "TIMING_NOT_CONFIRMED" in codes(result(timing_status=TimingStatus.DISPUTED))
    assert "ELAPSED_TIME_MISSING" in codes(result(elapsed_time=measure(None, "s")))
    with pytest.raises(ValidationError):
        result(elapsed_time=measure(-5, "s"))


def test_unsupported_distance_and_category_mismatch():
    assert "DISTANCE_CATEGORY_UNSUPPORTED" in codes(result(distance_category="7k"))
    assert "DISTANCE_CATEGORY_MISMATCH" in codes(result(distance=measure(10, "km")))


def test_records_imported_not_inferred_from_activities():
    body = {
        "record_type": "performance",
        "kind": "personal_record",
        "distance_category": "5k",
        "distance": {"status": "present", "value": 5000, "unit": "m"},
        "elapsed_time": {"status": "present", "value": 1320, "unit": "s"},
        "timing_status": "device",
        "interval": {"start": {"utc": "2026-03-01T07:00:00Z", "zone_status": "utc_reported"}},
    }
    doc = {
        "format": "koras-hc-import",
        "version": "1.0",
        "records": [{"source_record_id": "pr-5k", "record": body}, {"source_record_id": "pr-5k-again", "record": body}],
    }
    out = import_file(ctx(source="file.json"), data=json.dumps(doc).encode())
    assert len(out.records) == 2 and all(isinstance(r, PerformanceRecord) for r in out.records)
    fast_run = ActivityRecord(**envelope("a", distance=measure(5, "km"), elapsed_time=measure(1200, "s")))
    assert fast_run.record_type == "activity"  # nothing derives a performance record from an activity
