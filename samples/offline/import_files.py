"""Offline import of synthetic files through the sync engine (HC-SDK-090).

FIT files are recognised but refused in this distribution (licence review pending, HC-SDK-012)."""

from datetime import UTC, datetime, timedelta

from koras_health_connect import (
    ColumnMapping,
    ColumnSpec,
    ConsentGrant,
    DataCategory,
    Destination,
    HealthConnect,
    InMemoryCheckpointStore,
    InMemoryRecordSink,
    Purpose,
    RequestContext,
    SyncEngine,
)
from koras_health_connect.testing.fixtures import synthetic_gpx, synthetic_tcx, synthetic_workout_json


def main() -> None:
    sdk, verifier = HealthConnect.synthetic()
    now = datetime.now(UTC)
    for source in ("file.json", "file.gpx", "file.tcx", "file.csv"):
        sdk.consent_store.put(
            verifier.sign(
                ConsentGrant(
                    grant_id=f"files-{source}",
                    version=1,
                    tenant_id="sample-tenant",
                    subject_id="sample-user",
                    source_id=source,
                    categories=frozenset(DataCategory),
                    purposes=frozenset({Purpose.SYNC}),
                    destinations=frozenset({Destination.CONSUMER_STORAGE}),
                    issued_at=now - timedelta(minutes=1),
                    expires_at=now + timedelta(days=1),
                    issuer="synthetic-issuer",
                )
            )
        )
    sink = InMemoryRecordSink()
    engine = SyncEngine(sdk, sink, InMemoryCheckpointStore())

    def ctx(source: str) -> RequestContext:
        return RequestContext(
            tenant_id="sample-tenant",
            subject_id="sample-user",
            source_id=source,
            purpose=Purpose.SYNC,
            destination=Destination.CONSUMER_STORAGE,
        )

    workout = synthetic_workout_json(
        datetime(2026, 3, 1, 7, tzinfo=UTC), tenant_id="sample-tenant", subject_id="sample-user"
    )
    for source, files in (
        ("file.json", [workout, workout]),
        ("file.gpx", [synthetic_gpx()]),
        ("file.tcx", [synthetic_tcx(), b"<broken"]),
    ):
        for r in engine.import_files(ctx(source), files):
            print(
                f"{source}: status={r.status.value} persisted={r.records_persisted} "
                f"duplicates={r.duplicates_skipped} error={r.error_code}"
            )
    mapping = ColumnMapping(
        record_type="activity",
        start_column="start",
        fields={"sport": ColumnSpec(column="sport"), "distance": ColumnSpec(column="km", unit="km")},
    )
    csv_bytes = b"start,sport,km\n2026-03-02T07:00:00Z,running,5.2\n2026-03-03T07:00:00Z,walking,\n"
    (r,) = engine.import_files(ctx("file.csv"), [csv_bytes], mapping=mapping)
    print(f"file.csv: status={r.status.value} persisted={r.records_persisted}")


if __name__ == "__main__":
    main()
