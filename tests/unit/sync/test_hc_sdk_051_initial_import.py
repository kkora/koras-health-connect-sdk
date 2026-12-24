from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from koras_health_connect.abstractions.adapter import ReadQuery
from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose
from koras_health_connect.core.cancellation import CancellationToken
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.clock import FixedClock
from koras_health_connect.privacy.consent import ConsentGrant
from koras_health_connect.synchronization.checkpoint import InMemoryCheckpointStore, InMemoryRecordSink
from koras_health_connect.synchronization.engine import SyncEngine, SyncMode
from koras_health_connect.testing.fixtures import synthetic_gpx, synthetic_tcx, synthetic_workout_json
from tests.support.factories import T0, ctx
from tests.unit.sync.helpers import engine

pytestmark = pytest.mark.feature("HC-SDK-051")


def test_initial_multi_page_import_of_requested_window():
    eng, sink, store, sdk, _ = engine(days=14)
    q = ReadQuery(
        categories=frozenset({DataCategory.ACTIVITY, DataCategory.SLEEP}),
        page_size=5,
        start=datetime(2026, 1, 8, tzinfo=UTC),
    )
    r = eng.run(ctx(), q, mode=SyncMode.INITIAL)
    assert r.status.value == "completed" and r.mode is SyncMode.INITIAL
    assert all(rec.interval.start.utc >= q.start for rec in sink.records(ctx().scope))


def test_cancelled_batch_does_not_advance():
    eng, sink, store, *_ = engine(days=10)
    t = CancellationToken()
    real = sink.persist

    def cancel_after(batch):
        ack = real(batch)
        t.cancel("user")
        return ack

    sink.persist = cancel_after
    r = eng.run(ctx(), ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=4), cancel=t)
    assert r.status.value == "cancelled" and r.checkpoint_version is None


def file_sdk():
    clock = FixedClock(T0)
    sdk, verifier = HealthConnect.synthetic(clock=clock)
    for src in ("file.json", "file.gpx", "file.tcx"):
        sdk.consent_store.put(
            verifier.sign(
                ConsentGrant(
                    grant_id=f"g-{src}",
                    version=1,
                    tenant_id="tenant-a",
                    subject_id="subject-1",
                    source_id=src,
                    categories=frozenset(DataCategory),
                    purposes=frozenset(Purpose),
                    destinations=frozenset({Destination.CONSUMER_STORAGE}),
                    issued_at=T0 - timedelta(days=1),
                    expires_at=T0 + timedelta(days=30),
                    issuer="synthetic-issuer",
                )
            )
        )
    sink, store = InMemoryRecordSink(), InMemoryCheckpointStore()
    return SyncEngine(sdk, sink, store), sink, store


def test_file_backfill_out_of_order_and_idempotent_reimport():
    eng, sink, store = file_sdk()
    later = synthetic_workout_json(datetime(2026, 3, 5, tzinfo=UTC))
    earlier = synthetic_workout_json(datetime(2026, 3, 1, tzinfo=UTC))
    results = eng.import_files(ctx(source="file.json"), [later, earlier])
    assert [r.status.value for r in results] == ["completed", "completed"] and sink.count(ctx().scope, "file.json") == 4
    again = eng.import_files(ctx(source="file.json"), [earlier])
    assert again[0].records_persisted == 0 and again[0].duplicates_skipped == 2


def test_unauthorized_file_import_denied_and_malformed_file_failed():
    eng, sink, store = file_sdk()
    denied = eng.import_files(ctx(source="file.gpx", tenant="tenant-z"), [synthetic_gpx()])
    assert denied[0].status.value == "denied" and sink.calls == 0
    bad = eng.import_files(ctx(source="file.tcx"), [b"<TrainingCenterDatabase><broken"])
    assert bad[0].status.value == "failed" and bad[0].error_code == "HC-VAL-001"
    ok = eng.import_files(ctx(source="file.tcx"), [synthetic_tcx()])
    assert ok[0].records_persisted == 2


def test_failed_ack_on_file_leaves_no_checkpoint():
    eng, sink, store = file_sdk()
    sink.fail_next = 1
    (r,) = eng.import_files(ctx(source="file.json"), [synthetic_workout_json(datetime(2026, 3, 1, tzinfo=UTC))])
    assert r.status.value == "failed" and r.checkpoint_version is None
    (r2,) = eng.import_files(ctx(source="file.json"), [synthetic_workout_json(datetime(2026, 3, 1, tzinfo=UTC))])
    assert r2.status.value == "completed" and r2.records_persisted == 2


def test_path_import_confined_to_root(tmp_path):
    eng, sink, store = file_sdk()
    (tmp_path / "a.gpx").write_bytes(synthetic_gpx())
    ok = eng.import_files(ctx(source="file.gpx"), [tmp_path / "a.gpx"], root=tmp_path)
    assert ok[0].records_persisted == 2
    (tmp_path.parent / "outside.gpx").write_bytes(synthetic_gpx())  # exists: rejected by confinement only
    bad = eng.import_files(ctx(source="file.gpx"), [Path("..") / "outside.gpx"], root=tmp_path)
    assert bad[0].status.value == "failed"
