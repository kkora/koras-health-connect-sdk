"""Synthetic consumer integration: allowed and denied AI disclosure decisions (HC-SDK-090, HC-SDK-075).

A product-side MCP tool or AI feature would call ``sdk.ai.evaluate`` and forward only ``decision.payload``.
The SDK has no MCP or AI dependency; nothing is sent anywhere by this script.
"""

import json
from datetime import UTC, datetime, timedelta

from koras_health_connect import (
    ConsentGrant,
    DataCategory,
    Destination,
    HealthConnect,
    Purpose,
    ReadQuery,
    RequestContext,
)
from koras_health_connect.providers.synthetic import SyntheticProviderAdapter


def main() -> None:
    sdk, verifier = HealthConnect.synthetic()
    sdk.register_adapter(SyntheticProviderAdapter(days=3))
    now = datetime.now(UTC)
    cats = frozenset({DataCategory.ACTIVITY, DataCategory.WORKOUT, DataCategory.HEART_RATE, DataCategory.LOCATION})
    sdk.consent_store.put(
        verifier.sign(
            ConsentGrant(
                grant_id="ai-grant",
                version=1,
                tenant_id="sample-tenant",
                subject_id="sample-user",
                source_id="synthetic",
                categories=cats,
                purposes=frozenset({Purpose.SYNC, Purpose.AI_DISCLOSURE}),
                destinations=frozenset({Destination.CONSUMER_STORAGE, Destination.AI_ASSISTANT}),
                issued_at=now - timedelta(minutes=1),
                expires_at=now + timedelta(days=1),
                issuer="synthetic-issuer",
            )
        )
    )
    read_ctx = RequestContext(
        tenant_id="sample-tenant",
        subject_id="sample-user",
        source_id="synthetic",
        purpose=Purpose.SYNC,
        destination=Destination.CONSUMER_STORAGE,
    )
    records = list(sdk.read_page(read_ctx, ReadQuery(categories=cats, page_size=4)).records)
    ai_ctx = read_ctx.for_purpose(Purpose.AI_DISCLOSURE, Destination.AI_ASSISTANT)

    allowed = sdk.ai.evaluate(
        ai_ctx, records, include_paths=["record_type", "sport", "distance", "elapsed_time", "samples", "route"]
    )
    print(
        f"allowed: disclosed={allowed.records_disclosed}/{allowed.records_considered} "
        f"withheld={sorted({c for r in allowed.per_record for c in r.withheld_categories})}"
    )
    print("payload keys:", sorted({k for p in allowed.payload for k in p}))
    assert "route" not in json.dumps(allowed.payload), "location must be withheld without explicit AI permission"

    wrong_destination = sdk.ai.evaluate(read_ctx.for_purpose(Purpose.AI_DISCLOSURE, Destination.USER_DISPLAY), records)
    print(f"wrong destination: allowed={wrong_destination.allowed} reasons={wrong_destination.reasons}")

    sdk.revocation.revoke("sample-tenant", "sample-user", "ai-grant")
    after = sdk.ai.evaluate(ai_ctx, records)
    print(f"after revocation: allowed={after.allowed} disclosed={after.records_disclosed}")


if __name__ == "__main__":
    main()
