"""example_cloud: a fabricated cloud provider for exercising W4 primitives over MockTransport."""

from datetime import UTC, datetime, timedelta

from pydantic import SecretStr

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose, RequestContext
from koras_health_connect.authentication.tokens import ConnectionKey, TokenSet
from koras_health_connect.authentication.transport import json_response
from koras_health_connect.connections.manager import ConnectionManager
from koras_health_connect.models import ActivityRecord, Provenance, SportType, TimeInterval, measure
from koras_health_connect.models.values import Instant, ZoneStatus
from koras_health_connect.privacy.isolation import scoped_record_id
from koras_health_connect.providers.approved_providers.cloud import (
    CloudProviderAdapter,
    CloudProviderSpec,
    EndpointSpec,
)
from koras_health_connect.synchronization.checkpoint import InMemoryCheckpointStore, InMemoryRecordSink
from koras_health_connect.synchronization.engine import SyncEngine
from koras_health_connect.synchronization.retry import RetryPolicy
from tests.support.factories import T0
from tests.unit.connections.live import API, grant_connection, live_sdk

SPEC = CloudProviderSpec(
    source_id="example_cloud",
    adapter_id="example_cloud.v1",
    base_url=API,
    endpoints=(EndpointSpec(category=DataCategory.ACTIVITY, path="/v1/activities", history_days=90),),
    max_page_size=50,
)


def item(i, day=0, distance_m=5000):
    start = T0 - timedelta(days=30) + timedelta(days=day, hours=i)
    return {"id": f"a{i}", "rev": "1", "start": start.isoformat(), "seconds": 1800, "meters": distance_m, "kind": "run"}


def mapper(raw, ctx: RequestContext):
    start = datetime.fromisoformat(raw["start"]).astimezone(UTC)
    inst = Instant(utc=start, zone_status=ZoneStatus.UTC_REPORTED, original_offset_minutes=0)
    end = Instant(
        utc=start + timedelta(seconds=raw["seconds"]), zone_status=ZoneStatus.UTC_REPORTED, original_offset_minutes=0
    )
    prov = Provenance(
        source_id="example_cloud",
        source_namespace="example_cloud",
        source_record_id=raw["id"],
        source_record_version=raw["rev"],
        adapter_id=SPEC.adapter_id,
        adapter_version="1",
        sdk_version="0.1.0",
        ingested_at=T0,
    )
    return [
        ActivityRecord(
            record_id=scoped_record_id(ctx.scope, "example_cloud", raw["id"], raw["rev"]),
            scope=ctx.scope,
            provenance=prov,
            interval=TimeInterval(start=inst, end=end),
            sport=SportType.RUNNING,
            source_sport=raw["kind"],
            elapsed_time=measure(raw["seconds"], "s"),
            distance=measure(raw["meters"], "m"),
        )
    ]


def cloud_env(connection="conn-1", subject="subject-1"):
    sdk, verifier, tokens, transport, oauth, clock, sink = live_sdk()
    grant_connection(sdk, verifier, subject=subject)
    manager = ConnectionManager(sdk, tokens, retry=RetryPolicy(sdk.config.retry, sleeper=lambda s, c: False))

    def token_provider(ctx, force):
        if force:
            stored = tokens.get(ConnectionKey.from_context(ctx))
            tokens.rotate(
                ConnectionKey.from_context(ctx),
                stored.version,
                stored.validated_copy(expires_at=clock.now() - timedelta(seconds=1)),
            )
        return manager.access_token(ctx, oauth)

    adapter = CloudProviderAdapter(SPEC, mapper, transport, token_provider)
    entry = sdk.register_adapter(adapter)
    assert entry.state.value == "enabled", entry.reason
    ctx = RequestContext(
        tenant_id="tenant-a",
        subject_id=subject,
        source_id="example_cloud",
        connection_id=connection,
        purpose=Purpose.SYNC,
        destination=Destination.CONSUMER_STORAGE,
    )
    tokens.put(
        ConnectionKey.from_context(ctx),
        TokenSet(
            access_token=SecretStr("at-0"),
            refresh_token=SecretStr("rt-0"),
            expires_at=clock.now() + timedelta(hours=1),
            scopes=frozenset({"activity.read", "sleep.read"}),
        ),
    )
    manager.register(ctx, consent_grant_id="g-cloud", consent_version=1)
    engine = SyncEngine(
        sdk,
        InMemoryRecordSink(),
        InMemoryCheckpointStore(),
        retry=RetryPolicy(sdk.config.retry, sleeper=lambda s, c: c.cancelled),
    )
    return {
        "sdk": sdk,
        "verifier": verifier,
        "tokens": tokens,
        "transport": transport,
        "oauth": oauth,
        "clock": clock,
        "audit": sink,
        "manager": manager,
        "adapter": adapter,
        "ctx": ctx,
        "engine": engine,
    }


def page(items, nxt=None, status=200, headers=None):
    return json_response(status, {"items": items, **({"next": nxt} if nxt else {})}, headers)
