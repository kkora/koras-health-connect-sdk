"""Synthetic test factories (no real data)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose, RequestContext
from koras_health_connect.privacy.consent import ConsentGrant, HmacGrantVerifier

T0 = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)
KEY = b"k" * 32
VERIFIER = HmacGrantVerifier(KEY, trusted_issuers=["consumer-auth"])


def ctx(
    tenant="tenant-a",
    subject="subject-1",
    source="synthetic",
    purpose=Purpose.SYNC,
    destination=Destination.CONSUMER_STORAGE,
    connection=None,
) -> RequestContext:
    return RequestContext(
        tenant_id=tenant,
        subject_id=subject,
        source_id=source,
        connection_id=connection,
        purpose=purpose,
        destination=destination,
    )


def grant(
    *,
    tenant="tenant-a",
    subject="subject-1",
    source="synthetic",
    gid="g1",
    version=1,
    categories=tuple(DataCategory),
    purposes=tuple(Purpose),
    destinations=tuple(Destination),
    expires=T0 + timedelta(days=30),
    issued=T0 - timedelta(days=1),
    connection=None,
    scopes=(),
    sign=True,
    issuer="consumer-auth",
) -> ConsentGrant:
    g = ConsentGrant(
        grant_id=gid,
        version=version,
        tenant_id=tenant,
        subject_id=subject,
        source_id=source,
        connection_id=connection,
        categories=frozenset(categories),
        purposes=frozenset(purposes),
        destinations=frozenset(destinations),
        scopes=frozenset(scopes),
        issued_at=issued,
        expires_at=expires,
        issuer=issuer,
    )
    return VERIFIER.sign(g) if sign else g


def make_engine(*grants, registry=None, clock=None, **kw):
    from koras_health_connect.core.clock import FixedClock
    from koras_health_connect.privacy.consent import ConsentEvaluator, InMemoryConsentStore
    from koras_health_connect.privacy.engine import PolicyEngine
    from koras_health_connect.privacy.source_policy import PolicyRegistry

    store = InMemoryConsentStore()
    for g in grants:
        store.put(g)
    clock = clock or FixedClock(T0)
    engine = PolicyEngine(registry or PolicyRegistry(), ConsentEvaluator(store, VERIFIER, clock), clock=clock, **kw)
    return engine, store, clock


def synthetic_sdk(*, categories=None, adapter=None, **adapter_kw):
    """Synthetic SDK with the simulator registered and a signed all-purpose grant for tenant-a/subject-1."""
    from koras_health_connect.core.client import HealthConnect
    from koras_health_connect.core.clock import FixedClock
    from koras_health_connect.privacy.consent import ConsentGrant
    from koras_health_connect.providers.synthetic import SyntheticProviderAdapter

    clock = FixedClock(T0)
    sdk, verifier = HealthConnect.synthetic(clock=clock)
    adapter = adapter or SyntheticProviderAdapter(**adapter_kw)
    sdk.register_adapter(adapter)
    g = ConsentGrant(
        grant_id="g1",
        version=1,
        tenant_id="tenant-a",
        subject_id="subject-1",
        source_id="synthetic",
        categories=frozenset(categories or DataCategory),
        purposes=frozenset(Purpose),
        destinations=frozenset(Destination),
        issued_at=T0 - timedelta(days=1),
        expires_at=T0 + timedelta(days=30),
        issuer="synthetic-issuer",
    )
    sdk.consent_store.put(verifier.sign(g))
    return sdk, verifier, adapter, clock
