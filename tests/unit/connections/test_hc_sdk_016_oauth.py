from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest

from koras_health_connect.authentication.transport import NetworkDisabledTransport, json_response
from koras_health_connect.core.errors import (
    AuthorizationError,
    ContractValidationError,
    NetworkDisabledError,
    PolicyDeniedError,
    RateLimitedError,
    ReauthorizationRequiredError,
)
from tests.support.factories import ctx
from tests.unit.connections.live import BASE, grant_connection, live_sdk, token_ok

pytestmark = pytest.mark.feature("HC-SDK-016")
CB = "https://consumer.test/callback"


def setup(**kw):
    sdk, verifier, tokens, transport, oauth, clock, sink = live_sdk(**kw)
    grant_connection(sdk, verifier)
    return sdk, tokens, transport, oauth, clock, sink


def c():
    return ctx(source="example_cloud")


def test_successful_flow_with_state_and_pkce_and_no_token_leakage():
    sdk, tokens, transport, oauth, clock, sink = setup()
    req = oauth.begin(c(), "conn-1")
    q = parse_qs(urlsplit(req.url).query)
    assert q["code_challenge_method"] == ["S256"] and q["state"] == [req.state] and q["redirect_uri"] == [CB]
    transport.add("POST", f"{BASE}/token", token_ok())
    key = oauth.complete(c(), state=req.state, redirect_uri=CB, code="auth-code-123")
    assert tokens.get(key).access_token.get_secret_value() == "at-1"
    sent = transport.requests[-1]
    assert sent.masked_form["code"] == "***" and sent.masked_form["code_verifier"] == "***"
    blob = str([e.to_json_dict() for e in sink.events])
    assert "at-1" not in blob and "auth-code-123" not in blob and req.state not in blob


@pytest.mark.parametrize("mutation", ["state", "redirect", "expired", "error", "missing_code", "other_user"])
def test_state_redirect_and_provider_errors_fail_closed(mutation):
    sdk, tokens, transport, oauth, clock, sink = setup()
    req = oauth.begin(c(), "conn-1")
    kwargs = {"state": req.state, "redirect_uri": CB, "code": "x"}
    cx = c()
    if mutation == "state":
        kwargs["state"] = "forged"
    elif mutation == "redirect":
        kwargs["redirect_uri"] = "https://attacker.test/cb"
    elif mutation == "expired":
        clock.advance(seconds=601)
    elif mutation == "error":
        kwargs.update(code=None, error="access_denied")
    elif mutation == "missing_code":
        kwargs["code"] = None
    elif mutation == "other_user":
        cx = ctx(source="example_cloud", subject="subject-2")
    with pytest.raises(AuthorizationError):
        oauth.complete(cx, **kwargs)
    assert transport.requests == []
    # the real state is single-use: consumed by every attempt that presented it
    assert oauth.pending_count() == (1 if mutation == "state" else 0)


@pytest.mark.parametrize(
    ("resp", "exc"),
    [
        (json_response(400, {"error": "invalid_client"}), AuthorizationError),
        (json_response(400, {"error": "invalid_grant"}), ReauthorizationRequiredError),
        (json_response(429, {}, {"Retry-After": "30"}), RateLimitedError),
        (json_response(200, {"token_type": "Bearer"}), ContractValidationError),
        (json_response(200, {"access_token": "a", "token_type": "mac"}), ContractValidationError),
        (json_response(200, {"access_token": "a", "token_type": "Bearer", "scope": "admin.write"}), AuthorizationError),
    ],
)
def test_token_endpoint_errors_and_scope_escalation(resp, exc):
    sdk, tokens, transport, oauth, *_ = setup()
    req = oauth.begin(c(), "conn-1")
    transport.add("POST", f"{BASE}/token", resp)
    with pytest.raises(exc):
        oauth.complete(c(), state=req.state, redirect_uri=CB, code="x")


def test_unapproved_provider_disabled_live_or_missing_consent_fail_closed():
    sdk, verifier, tokens, transport, oauth, *_ = live_sdk()
    with pytest.raises(PolicyDeniedError):
        oauth.begin(c(), "conn-1")  # no consent for the connection category
    sdk2, verifier2, *_rest, oauth2, _clock, _sink = live_sdk(enabled=False)
    grant_connection(sdk2, verifier2)
    with pytest.raises(PolicyDeniedError):
        oauth2.begin(c(), "conn-1")
    with pytest.raises(AuthorizationError):
        oauth.begin(ctx(source="garmin"), "conn-1")


def test_default_transport_never_contacts_network():
    with pytest.raises(NetworkDisabledError):
        NetworkDisabledTransport().request("POST", "https://example.test/token")
    with pytest.raises(ContractValidationError):
        from koras_health_connect.authentication.oauth import OAuthProviderConfig

        OAuthProviderConfig(
            source_id="example_cloud",
            authorize_url="http://insecure.test/a",
            token_url=f"{BASE}/t",
            client_id="x",
            redirect_uri=CB,
            scopes=frozenset(),
        )
    _ = timedelta(0)


def test_flow_bound_to_one_connection():
    sdk, tokens, transport, oauth, *_ = setup()
    with pytest.raises(AuthorizationError):
        oauth.begin(ctx(source="example_cloud", connection="conn-9"), "conn-1")
    req = oauth.begin(c(), "conn-1")
    transport.add("POST", f"{BASE}/token", token_ok())
    with pytest.raises(AuthorizationError):
        oauth.complete(ctx(source="example_cloud", connection="conn-2"), state=req.state, redirect_uri=CB, code="x")
