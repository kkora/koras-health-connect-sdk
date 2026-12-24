"""Synthetic provider sync: retries, storage failure and resume, revocation (HC-SDK-090)."""

from datetime import UTC, datetime, timedelta

from koras_health_connect import (
    ConsentGrant,
    DataCategory,
    Destination,
    HealthConnect,
    InMemoryCheckpointStore,
    InMemoryRecordSink,
    Purpose,
    ReadQuery,
    RequestContext,
    SyncEngine,
)
from koras_health_connect.providers.synthetic import FaultPlan, SyntheticProviderAdapter
from koras_health_connect.synchronization.retry import RetryPolicy


def main() -> None:
    sdk, verifier = HealthConnect.synthetic()
    sdk.register_adapter(
        SyntheticProviderAdapter(
            days=12, faults=FaultPlan(rate_limited_on_pages=frozenset({1}), retry_after_seconds=0.01)
        )
    )
    now = datetime.now(UTC)
    sdk.consent_store.put(
        verifier.sign(
            ConsentGrant(
                grant_id="sample-grant",
                version=1,
                tenant_id="sample-tenant",
                subject_id="sample-user",
                source_id="synthetic",
                categories=frozenset({DataCategory.ACTIVITY, DataCategory.HEART_RATE}),
                purposes=frozenset({Purpose.SYNC}),
                destinations=frozenset({Destination.CONSUMER_STORAGE}),
                issued_at=now - timedelta(minutes=1),
                expires_at=now + timedelta(days=1),
                issuer="synthetic-issuer",
            )
        )
    )
    ctx = RequestContext(
        tenant_id="sample-tenant",
        subject_id="sample-user",
        source_id="synthetic",
        purpose=Purpose.SYNC,
        destination=Destination.CONSUMER_STORAGE,
    )
    sink = InMemoryRecordSink()
    engine = SyncEngine(sdk, sink, InMemoryCheckpointStore(), retry=RetryPolicy(sdk.config.retry))
    query = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=5)

    sink.fail_next = 1  # first persist fails: checkpoint must not advance
    for label in ("storage failure", "resume", "replay"):
        r = engine.run(ctx, query, resume=label != "replay")
        print(
            f"{label}: status={r.status.value} persisted={r.records_persisted} duplicates={r.duplicates_skipped} "
            f"retries={r.retries} checkpoint={r.checkpoint_version} error={r.error_code}"
        )
    revoked = sdk.revocation.revoke("sample-tenant", "sample-user", "sample-grant")
    print(f"revoked: cleanup_tasks={len(revoked.cleanup_tasks)}")
    r = engine.run(ctx, query)
    print(f"after revocation: status={r.status.value} error={r.error_code}")


if __name__ == "__main__":
    main()
