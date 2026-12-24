"""A production-mode SDK wired to a *synthetic* cloud provider ("example_cloud") over a MockTransport.

"example_cloud" is fabricated for tests. Its endpoints and response shapes are invented and are not
attributed to any real provider. No network is used (MockTransport never opens sockets).
"""

from datetime import timedelta

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose
from koras_health_connect.authentication.oauth import OAuthClient, OAuthProviderConfig
from koras_health_connect.authentication.tokens import TokenStore
from koras_health_connect.authentication.transport import MockTransport, json_response
from koras_health_connect.core.client import HealthConnect
from koras_health_connect.core.clock import FixedClock
from koras_health_connect.core.config import SDKConfig, SdkMode
from koras_health_connect.privacy.audit import AuditLogger
from koras_health_connect.privacy.consent import ConsentGrant, HmacGrantVerifier, InMemoryConsentStore
from koras_health_connect.privacy.encryption import AesGcmVault
from koras_health_connect.privacy.source_policy import PolicyRegistry, SourcePolicy, SourceStatus, builtin_policies
from tests.support.factories import T0

BASE = "https://auth.example-cloud.test"
API = "https://api.example-cloud.test"
CATS = frozenset({DataCategory.ACTIVITY, DataCategory.HEART_RATE, DataCategory.CONNECTION, DataCategory.SLEEP})


class ConsumerConsentStore(InMemoryConsentStore):
    """Stands in for a consumer's durable store (production mode refuses the reference class itself)."""


class ConsumerAuditSink:
    def __init__(self):
        self.events = []

    def append(self, e):
        self.events.append(e)


def example_policy(**kw):
    base = {
        "source_id": "example_cloud",
        "policy_version": "test-1",
        "status": SourceStatus.APPROVED,
        "approval_evidence_ref": "synthetic-test-provider",
        "allowed_categories": CATS,
        "allowed_purposes": frozenset({Purpose.SYNC}),
        "allowed_destinations": frozenset({Destination.CONSUMER_STORAGE}),
        "live_access": True,
    }
    base.update(kw)
    return SourcePolicy(**base)


def live_sdk(*, enabled=True, policy=None, scopes=("activity.read", "sleep.read")):
    clock = FixedClock(T0)
    verifier = HmacGrantVerifier(b"v" * 32, ["consumer-auth"])
    store, sink = ConsumerConsentStore(), ConsumerAuditSink()
    cfg = SDKConfig(
        mode=SdkMode.PRODUCTION,
        allow_network=True,
        enabled_live_providers=frozenset({"example_cloud"}) if enabled else frozenset(),
    )
    reg = PolicyRegistry([*builtin_policies(), policy or example_policy()])
    sdk = HealthConnect(cfg, grant_verifier=verifier, consent_store=store, audit_sink=sink, clock=clock, policies=reg)
    vault = AesGcmVault(AesGcmVault.generate_key())
    tokens = TokenStore(vault, production=True, audit=AuditLogger(sink, clock=clock))
    transport = MockTransport()
    oauth = OAuthClient(
        sdk,
        OAuthProviderConfig(
            source_id="example_cloud",
            authorize_url=f"{BASE}/authorize",
            token_url=f"{BASE}/token",
            revoke_url=f"{BASE}/revoke",
            client_id="synthetic-client",
            redirect_uri="https://consumer.test/callback",
            scopes=frozenset(scopes),
        ),
        tokens,
        transport,
    )
    return sdk, verifier, tokens, transport, oauth, clock, sink


def grant_connection(sdk, verifier, *, subject="subject-1", connection=None, gid="g-cloud", version=1, scopes=()):
    sdk.consent_store.put(
        verifier.sign(
            ConsentGrant(
                grant_id=gid,
                version=version,
                tenant_id="tenant-a",
                subject_id=subject,
                source_id="example_cloud",
                connection_id=connection,
                categories=CATS,
                purposes=frozenset({Purpose.SYNC}),
                destinations=frozenset({Destination.CONSUMER_STORAGE}),
                scopes=frozenset(scopes),
                issued_at=T0 - timedelta(days=1),
                expires_at=T0 + timedelta(days=30),
                issuer="consumer-auth",
            )
        )
    )


def token_ok(access="at-1", refresh="rt-1", scope="activity.read sleep.read", expires_in=3600):
    body = {"access_token": access, "token_type": "Bearer", "expires_in": expires_in, "scope": scope}
    if refresh:
        body["refresh_token"] = refresh
    return json_response(200, body)
