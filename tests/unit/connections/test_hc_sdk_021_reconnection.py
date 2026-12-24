import pytest

from koras_health_connect.authentication.tokens import ConnectionKey
from koras_health_connect.core.errors import AuthorizationError, ConcurrencyConflictError
from tests.unit.connections.cloud import cloud_env
from tests.unit.connections.live import BASE, grant_connection, token_ok

pytestmark = pytest.mark.feature("HC-SDK-021")
CB = "https://consumer.test/callback"


def needs_reauth(e):
    """The provider rejected the credentials: the connection now requires reauthorization (token dropped)."""
    from koras_health_connect.core.errors import ReauthorizationRequiredError

    e["manager"].record_error(e["ctx"], ReauthorizationRequiredError())
    assert e["manager"].get(e["ctx"]).state.value == "reauth_required"


def reauth(e, access="at-re"):
    req = e["oauth"].begin(e["ctx"], e["ctx"].connection_id)
    e["transport"].add("POST", f"{BASE}/token", token_ok(access=access))
    return e["oauth"].complete(e["ctx"], state=req.state, redirect_uri=CB, code="new-code")


def test_reconnect_with_new_consent_replaces_state_atomically():
    e = cloud_env()
    e["manager"].accounts.bind(e["ctx"], "acct-1")
    e["manager"].revoke(e["ctx"])
    grant_connection(e["sdk"], e["verifier"], version=2)
    key = reauth(e)
    conn = e["manager"].reconnect(
        e["ctx"], new_consent_grant_id="g-cloud", new_consent_version=2, provider_account_id="acct-1", key=key
    )
    assert conn.state.value == "connected" and conn.consent_version == 2
    assert e["tokens"].get(ConnectionKey.from_context(e["ctx"])).access_token.get_secret_value() == "at-re"


def test_stale_grant_cannot_reactivate():
    e = cloud_env()
    needs_reauth(e)
    key = reauth(e)
    with pytest.raises(AuthorizationError):
        e["manager"].reconnect(
            e["ctx"], new_consent_grant_id="g-cloud", new_consent_version=1, provider_account_id="acct-1", key=key
        )


def test_mismatched_account_keeps_connection_denied_and_drops_token():
    e = cloud_env()
    e["manager"].accounts.bind(e["ctx"], "acct-1")
    grant_connection(e["sdk"], e["verifier"], version=2)
    needs_reauth(e)
    key = reauth(e)
    with pytest.raises(AuthorizationError):
        e["manager"].reconnect(
            e["ctx"], new_consent_grant_id="g-cloud", new_consent_version=2, provider_account_id="acct-OTHER", key=key
        )
    assert e["manager"].get(e["ctx"]).state.value == "reauth_required"
    assert e["tokens"].get(ConnectionKey.from_context(e["ctx"])) is None


def test_cannot_change_another_users_connection():
    e = cloud_env()
    other_key = ConnectionKey(
        tenant_id="tenant-a", subject_id="subject-2", source_id="example_cloud", connection_id="conn-1"
    )
    with pytest.raises(AuthorizationError):
        e["manager"].reconnect(
            e["ctx"], new_consent_grant_id="g", new_consent_version=5, provider_account_id="a", key=other_key
        )
    with pytest.raises(ConcurrencyConflictError):
        e["manager"].register(e["ctx"])


def test_stale_grant_rejection_drops_new_token():
    e = cloud_env()
    needs_reauth(e)
    key = reauth(e)
    with pytest.raises(AuthorizationError):
        e["manager"].reconnect(
            e["ctx"], new_consent_grant_id="g-cloud", new_consent_version=1, provider_account_id="acct-1", key=key
        )
    assert e["tokens"].get(key) is None and e["manager"].get(e["ctx"]).state.value == "reauth_required"


def test_account_tombstone_survives_revocation():
    e = cloud_env()
    e["manager"].accounts.bind(e["ctx"], "acct-1")
    e["manager"].revoke(e["ctx"])
    assert e["manager"].get(e["ctx"]).account_ref is not None
    assert e["manager"].accounts.resolve("tenant-a", "example_cloud", "acct-1") is None  # inbound disabled
    grant_connection(e["sdk"], e["verifier"], version=2)
    key = reauth(e)
    with pytest.raises(AuthorizationError):
        e["manager"].reconnect(
            e["ctx"], new_consent_grant_id="g-cloud", new_consent_version=2, provider_account_id="acct-2", key=key
        )


def test_oauth_flow_cannot_overwrite_a_live_connections_token():
    e = cloud_env()
    e["manager"].accounts.bind(e["ctx"], "acct-1")
    with pytest.raises(ConcurrencyConflictError):
        reauth(e, access="at-from-other-account")
    stored = e["tokens"].get(ConnectionKey.from_context(e["ctx"]))
    assert stored.access_token.get_secret_value() == "at-0" and e["manager"].get(e["ctx"]).state.value == "connected"


def test_rejected_reconnect_of_a_revoked_connection_stays_revoked():
    e = cloud_env()
    e["manager"].accounts.bind(e["ctx"], "acct-1")
    e["manager"].revoke(e["ctx"])
    key = reauth(e)
    with pytest.raises(AuthorizationError):  # stale consent version
        e["manager"].reconnect(
            e["ctx"], new_consent_grant_id="g-cloud", new_consent_version=1, provider_account_id="acct-1", key=key
        )
    assert e["manager"].get(e["ctx"]).state.value == "revoked" and e["tokens"].get(key) is None
