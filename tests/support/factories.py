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
