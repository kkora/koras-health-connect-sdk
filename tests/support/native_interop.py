"""Receiver setup shared by the interop tests and ``tooling/native_checks.py``. Synthetic data only."""

from __future__ import annotations

from datetime import timedelta

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.clock import FixedClock
from koras_health_connect.mobile import NativeHandoffReceiver
from koras_health_connect.mobile.handoff import HandoffResult
from koras_health_connect.privacy.consent import ConsentGrant
from koras_health_connect.privacy.source_policy import PolicyRegistry, SourcePolicy, SourceStatus, builtin_policies
from tests.support.factories import T0, ctx

ORIGIN = "com.example.synthetic.tracker"
SOURCES = {
    "ios_healthkit": "apple_healthkit",
    "android_health_connect": "android_health_connect",
    "samsung_health": "samsung_health",
}
EXPECTED_RECORDS = {"ios_healthkit": 8, "android_health_connect": 8, "samsung_health": 3}
_CATEGORIES = frozenset({DataCategory.HEART_RATE, DataCategory.WELLNESS, DataCategory.ACTIVITY, DataCategory.ENERGY})


def receive(
    platform: str, payload: bytes, signature: str, key: bytes, *, origins: tuple[str, ...] = (ORIGIN,)
) -> HandoffResult:
    """Verify one envelope with a fresh receiver whose clock stands at the envelope's creation time."""
    source = SOURCES[platform]
    policies = [p for p in builtin_policies() if p.source_id != source]
    policies.append(
        SourcePolicy(
            source_id=source,
            policy_version="native-interop",
            status=SourceStatus.APPROVED,
            approval_evidence_ref="synthetic-native-interop",  # test-only: no platform approval exists
            allowed_categories=_CATEGORIES,
            allowed_purposes={Purpose.SYNC},
            allowed_destinations={Destination.CONSUMER_STORAGE},
        )
    )
    sdk, verifier = HealthConnect.synthetic(clock=FixedClock(T0), policies=PolicyRegistry(policies))
    grant = ConsentGrant(
        grant_id="native-grant",
        version=1,
        tenant_id="tenant-a",
        subject_id="subject-1",
        source_id=source,
        categories=_CATEGORIES,
        purposes=frozenset({Purpose.SYNC}),
        destinations=frozenset({Destination.CONSUMER_STORAGE}),
        issued_at=T0 - timedelta(days=1),
        expires_at=T0 + timedelta(days=1),
        issuer="synthetic-issuer",
    )
    sdk.consent_store.put(verifier.sign(grant))
    return NativeHandoffReceiver(sdk, key, allowed_origins=origins).receive(ctx(source=source), payload, signature)
