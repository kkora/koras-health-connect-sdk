# Getting started

This guide runs entirely offline with synthetic data. Nothing here contacts a provider.

## Install

```text
pip install koras-health-connect-sdk            # not published yet: install the locally built wheel
pip install "koras-health-connect-sdk[crypto]"  # optional AES-256-GCM reference vault
```

Python 3.12 or 3.13 is required.

## 1. Create an SDK instance and register the synthetic provider

```python
from koras_health_connect import (
    ConsentGrant, DataCategory, Destination, HealthConnect, Purpose, ReadQuery, RequestContext,
    InMemoryCheckpointStore, InMemoryRecordSink, SyncEngine,
)
from koras_health_connect.providers.synthetic import SyntheticProviderAdapter
from datetime import datetime, timedelta, timezone

sdk, verifier = HealthConnect.synthetic()          # synthetic mode, in-memory components
sdk.register_adapter(SyntheticProviderAdapter())   # fabricated data, no network
```

## 2. Record consent (issued and signed by *your* product, verified by the SDK)

```python
now = datetime.now(timezone.utc)
grant = ConsentGrant(
    grant_id="demo-grant", version=1, tenant_id="tenant-demo", subject_id="user-123", source_id="synthetic",
    categories=frozenset({DataCategory.ACTIVITY, DataCategory.HEART_RATE}),
    purposes=frozenset({Purpose.SYNC, Purpose.AI_DISCLOSURE}),
    destinations=frozenset({Destination.CONSUMER_STORAGE, Destination.AI_ASSISTANT}),
    issued_at=now - timedelta(minutes=1), expires_at=now + timedelta(days=30), issuer="synthetic-issuer",
)
sdk.consent_store.put(verifier.sign(grant))
```

## 3. Synchronize into your storage with safe checkpoints

```python
ctx = RequestContext(tenant_id="tenant-demo", subject_id="user-123", source_id="synthetic",
                     purpose=Purpose.SYNC, destination=Destination.CONSUMER_STORAGE)
sink, checkpoints = InMemoryRecordSink(), InMemoryCheckpointStore()   # replace with your durable storage
engine = SyncEngine(sdk, sink, checkpoints)
result = engine.run(ctx, ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=5))
assert result.status.value == "completed"
print(result.records_persisted, "records persisted; checkpoint version", result.checkpoint_version)
```

Running it again is safe: exact replays are skipped (`duplicates_skipped`).

## 4. Ask the SDK before disclosing data to an AI assistant

```python
records = sink.records(ctx.scope)
ai_ctx = ctx.for_purpose(Purpose.AI_DISCLOSURE, Destination.AI_ASSISTANT)
decision = sdk.ai.evaluate(ai_ctx, records, include_paths=["sport", "distance", "elapsed_time"])
print(decision.allowed, decision.records_disclosed)   # payload has no IDs, routes or extensions
```

## 5. Revoke and verify denial

```python
sdk.revocation.revoke("tenant-demo", "user-123", "demo-grant")
denied = engine.run(ctx, ReadQuery(categories=frozenset({DataCategory.ACTIVITY})))
assert denied.status.value == "denied"
```

Next: [configuration](configuration.md) · [consent and policy](consent-and-policy.md) ·
[file import](file-import.md) · [synchronization](synchronization.md) · [privacy and AI](privacy-and-ai.md) ·
[providers](providers.md) · [errors](errors.md) · [API reference](api-reference.md) · [versioning](versioning.md)
