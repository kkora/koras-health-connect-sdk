"""Regression tests for the independent Wave 2 review findings."""

import json
import time
from datetime import UTC, datetime

import pytest

from koras_health_connect.core.config import FileLimits
from koras_health_connect.core.errors import ContractValidationError, LimitExceededError
from koras_health_connect.file_import import import_file
from koras_health_connect.file_import.tabular import ColumnMapping, ColumnSpec
from koras_health_connect.models import ActivityRecord, WorkoutRecord
from koras_health_connect.testing.fixtures import synthetic_tcx, synthetic_workout_json
from tests.support.factories import ctx

START = datetime(2026, 3, 1, 7, tzinfo=UTC)


@pytest.mark.feature("HC-SDK-032")
def test_one_implausible_sample_does_not_discard_the_workout():
    doc = json.loads(synthetic_workout_json(START, seconds=20, laps=1))
    for sample, hr in zip(doc["records"][1]["record"]["samples"], (0, 150, 15), strict=True):
        sample["heart_rate"] = hr
    r = import_file(ctx(source="file.json"), data=json.dumps(doc).encode())
    w = next(x for x in r.records if isinstance(x, WorkoutRecord))
    assert [s.heart_rate for s in w.samples] == [None, 150, None]
    assert w.provenance.lineage[-1].step == "quality.values_removed"
    assert any(i.code == "SAMPLE_VALUES_REMOVED" for i in r.issues)
    assert any(isinstance(x, ActivityRecord) for x in r.records)


@pytest.mark.feature("HC-SDK-013", "HC-SDK-014")
def test_xml_element_flood_rejected_while_parsing():
    flood = b"<gpx>" + b"<a/>" * 300_000 + b"</gpx>"
    start = time.perf_counter()
    with pytest.raises(LimitExceededError):
        import_file(ctx(source="file.gpx"), data=flood, limits=FileLimits(max_xml_elements=1000))
    assert time.perf_counter() - start < 2


@pytest.mark.feature("HC-SDK-014")
def test_tcx_lap_end_not_derived_and_skipped_lap_voids_totals():
    data = synthetic_tcx(laps=2).replace(b'<Lap StartTime="2026-03-01T07:00:00Z">', b"<Lap>", 1)
    r = import_file(ctx(source="file.tcx"), data=data)
    a = next(x for x in r.records if isinstance(x, ActivityRecord))
    w = next(x for x in r.records if isinstance(x, WorkoutRecord))
    assert a.distance.status.value == "missing" and all(lap.interval.end is None for lap in w.laps)
    assert a.interval.end == w.samples[-1].time  # observed, not derived from timer totals


@pytest.mark.feature("HC-SDK-014")
@pytest.mark.parametrize("bad", [b"<TotalTimeSeconds>1e12</TotalTimeSeconds>", b"<Speed>inf</Speed>"])
def test_extreme_tcx_values_are_contained(bad):
    data = (
        synthetic_tcx(laps=1)
        .replace(
            b"<TotalTimeSeconds>100</TotalTimeSeconds>",
            bad if b"Total" in bad else b"<TotalTimeSeconds>100</TotalTimeSeconds>",
        )
        .replace(
            b"<ns3:Speed>3.0</ns3:Speed>",
            b"<ns3:Speed>inf</ns3:Speed>" if b"inf" in bad else b"<ns3:Speed>3.0</ns3:Speed>",
        )
    )
    r = import_file(ctx(source="file.tcx"), data=data)
    assert all("input_value" not in i.code for i in r.issues)


@pytest.mark.feature("HC-SDK-015")
def test_csv_row_field_flood_rejected_before_materialization():
    m = ColumnMapping(record_type="activity", start_column="start", fields={"sport": ColumnSpec(column="sport")})
    data = b"start,sport\n" + b"," * 2_000_000 + b"\n"
    with pytest.raises(LimitExceededError):
        import_file(ctx(source="file.csv"), data=data, mapping=m)


@pytest.mark.feature("HC-SDK-058", "HC-SDK-015")
def test_corrections_retained_and_record_types_never_collide():
    from tests.unit.sync.test_hc_sdk_051_initial_import import file_sdk

    eng, sink, store = file_sdk()
    from koras_health_connect.privacy.consent import ConsentGrant  # noqa: F401

    eng.sdk.consent_store.put(
        eng.sdk.consent_store.get("tenant-a", "subject-1", "g-file.json").validated_copy(
            grant_id="g-csv", source_id="file.csv", signature=None
        )
    )
    # sign the new grant with the same verifier used by file_sdk
    grant = eng.sdk.consent_store.get("tenant-a", "subject-1", "g-csv")
    eng.sdk.consent_store._grants[("tenant-a", "subject-1")]["g-csv"] = eng.sdk.consent._verifier.sign(grant)
    m = ColumnMapping(
        record_type="activity", id_column="id", start_column="s", fields={"distance": ColumnSpec(column="d", unit="m")}
    )
    first = eng.import_files(ctx(source="file.csv"), [b"id,s,d\n1,2026-03-01T07:00:00Z,1000\n"], mapping=m)
    fixed = eng.import_files(ctx(source="file.csv"), [b"id,s,d\n1,2026-03-01T07:00:00Z,1500\n"], mapping=m)
    assert first[0].records_persisted == 1 and fixed[0].status.value == "completed_with_conflicts"
    (conflict,) = eng.conflicts.list(ctx(source="file.csv"))
    accepted = eng.accept_conflict(ctx(source="file.csv"), conflict.conflict_id)
    assert accepted.records_persisted == 1
    assert sink.records(ctx().scope, "file.csv")[0].distance.value == 1500
    wm = ColumnMapping(
        record_type="wellness",
        id_column="id",
        start_column="s",
        end_column="e",
        constant_metric="steps",
        fields={"value": ColumnSpec(column="v", unit="count")},
    )
    w = eng.import_files(
        ctx(source="file.csv"), [b"id,s,e,v\n1,2026-03-01T00:00:00Z,2026-03-02T00:00:00Z,900\n"], mapping=wm
    )
    assert w[0].records_persisted == 1  # same "1" in another record type is a different record


@pytest.mark.feature("HC-SDK-058")
def test_in_batch_differing_duplicates_reported_as_conflicts():
    from tests.unit.sync.test_hc_sdk_051_initial_import import file_sdk

    eng, sink, _ = file_sdk()
    rows = [
        {
            "source_record_id": "x",
            "record": {
                "record_type": "body",
                "metric": "weight",
                "value": {"status": "present", "value": v, "unit": "kg"},
                "interval": {"start": {"utc": "2026-03-01T07:00:00Z", "zone_status": "utc_reported"}},
            },
        }
        for v in (70, 71)
    ]
    stats = dict.fromkeys(("rejected", "dups", "conflicts", "cands"), 0)
    from koras_health_connect.models import parse_record
    from tests.support.records import envelope

    a = parse_record(
        {
            **rows[0]["record"],
            **{k: v for k, v in envelope("x").items() if k != "interval"},
            "scope": envelope("x")["scope"].to_json_dict(),
            "provenance": envelope("x")["provenance"].to_json_dict(),
        }
    )
    b = a.validated_copy(value=a.value.validated_copy(value=71.0, original_value=71.0))
    accepted, _ = eng._prepare(ctx(), [a, b], stats)
    assert len(accepted) == 1 and stats["conflicts"] == 1 and stats["dups"] == 0
    assert "71.0" not in json.dumps([c.to_json_dict() for c in eng.conflicts.list(ctx())])


@pytest.mark.feature("HC-SDK-057")
def test_same_activity_in_two_files_flagged_as_candidate():
    from tests.unit.sync.test_hc_sdk_051_initial_import import file_sdk

    eng, sink, _ = file_sdk()
    a = synthetic_workout_json(START)
    b = synthetic_workout_json(START, laps=3, record_key="second-export")  # same activity, another export
    out = eng.import_files(ctx(source="file.json"), [a, b])
    assert [r.records_persisted for r in out] == [2, 2]
    assert eng.candidates(ctx(source="file.json"))


@pytest.mark.feature("HC-SDK-051")
def test_one_untyped_failure_does_not_abort_the_file_batch(monkeypatch):
    from koras_health_connect.file_import import importer
    from tests.unit.sync.test_hc_sdk_051_initial_import import file_sdk

    eng, sink, _ = file_sdk()
    real = importer.import_file
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("boom /secret/path")
        return real(*a, **k)

    monkeypatch.setattr("koras_health_connect.file_import.import_file", flaky)
    out = eng.import_files(
        ctx(source="file.json"),
        [synthetic_workout_json(START), synthetic_workout_json(datetime(2026, 4, 1, tzinfo=UTC))],
    )
    assert [r.status.value for r in out] == ["failed", "completed"] and "secret" not in out[0].model_dump_json()


@pytest.mark.feature("HC-SDK-026")
def test_generic_training_label_not_guessed_as_strength():
    from koras_health_connect.normalization.sports import map_sport

    assert map_sport("csv", "training")[0].value == "other"
    assert ContractValidationError  # imported for completeness of the error taxonomy


@pytest.mark.feature("HC-SDK-058")
def test_conflict_acceptance_bound_to_source_and_content():
    from koras_health_connect.core.errors import NotFoundError
    from koras_health_connect.synchronization.conflict import ConflictKind
    from tests.support.records import envelope
    from tests.unit.sync.test_hc_sdk_051_initial_import import file_sdk

    eng, sink, _ = file_sdk()
    rec = ActivityRecord(**envelope("x", source="file.json"))
    c1 = eng.conflicts.record(
        ctx(source="file.json"),
        ConflictKind.SAME_IDENTITY_DIFFERENT_CONTENT,
        (rec.record_id,),
        ("file.json",),
        ("distance",),
        incoming=rec,
    )
    with pytest.raises(NotFoundError):
        eng.accept_conflict(ctx(source="file.gpx"), c1.conflict_id)  # another source cannot persist it
    changed = rec.validated_copy(sport="cycling")
    c2 = eng.conflicts.record(
        ctx(source="file.json"),
        ConflictKind.SAME_IDENTITY_DIFFERENT_CONTENT,
        (rec.record_id,),
        ("file.json",),
        ("distance",),
        incoming=changed,
    )
    assert c1.conflict_id != c2.conflict_id  # different incoming content never reuses a conflict ID
    assert eng.accept_conflict(ctx(source="file.json"), c1.conflict_id).records_persisted == 1


@pytest.mark.feature("HC-SDK-015")
def test_csv_bound_applies_to_logical_rows_spanning_quoted_lines():
    m = ColumnMapping(record_type="activity", start_column="start", fields={"sport": ColumnSpec(column="sport")})
    body = '"' + ("a,\n" * 300_000) + '"'
    data = f"start,sport\n2026-03-01T07:00:00Z,{body}\n".encode()
    with pytest.raises(LimitExceededError):
        import_file(ctx(source="file.csv"), data=data, mapping=m, limits=FileLimits(max_line_bytes=65536))


@pytest.mark.feature("HC-SDK-015")
def test_csv_bound_not_fooled_by_literal_quotes_in_unquoted_fields():
    m = ColumnMapping(record_type="activity", start_column="start", fields={"sport": ColumnSpec(column="sport")})
    data = ('start,sport\n2026-03-01T07:00:00Z,a"b,"\n' + 'x","y\n' * 200_000).encode()
    with pytest.raises((LimitExceededError, ContractValidationError)):
        import_file(ctx(source="file.csv"), data=data, mapping=m, limits=FileLimits(max_line_bytes=65536))
