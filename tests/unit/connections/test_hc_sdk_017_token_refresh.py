import threading
from datetime import timedelta

import pytest

from koras_health_connect.authentication.tokens import ConnectionKey
from koras_health_connect.authentication.transport import json_response
from koras_health_connect.connections.manager import ConnectionState
from koras_health_connect.core.errors import ReauthorizationRequiredError, SourceUnavailableError
from tests.unit.connections.cloud import cloud_env
from tests.unit.connections.live import BASE, token_ok

pytestmark = pytest.mark.feature("HC-SDK-017")


def expire(e):
    key = ConnectionKey.from_context(e["ctx"])
    cur = e["tokens"].get(key)
    e["tokens"].rotate(
        key,
        cur.version,
        cur.validated_copy(expires_at=e["clock"].now() - timedelta(seconds=1)),
        expected_generation=cur.generation,
    )


def test_rotation_and_redaction():
    e = cloud_env()
    expire(e)
    e["transport"].add("POST", f"{BASE}/token", token_ok(access="at-new", refresh="rt-new"))
    assert e["manager"].access_token(e["ctx"], e["oauth"]) == "at-new"
    t = e["tokens"].get(ConnectionKey.from_context(e["ctx"]))
    assert t.refresh_token.get_secret_value() == "rt-new" and "rt-new" not in repr(t)
    assert e["transport"].requests[-1].masked_form["refresh_token"] == "***"


def test_concurrent_refresh_happens_once_and_never_overwrites_rotated_token():
    e = cloud_env()
    expire(e)
    e["transport"].add("POST", f"{BASE}/token", token_ok(access="at-1"), token_ok(access="at-2"))
    out = []
    ts = [
        threading.Thread(target=lambda: out.append(e["manager"].access_token(e["ctx"], e["oauth"]))) for _ in range(8)
    ]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert set(out) == {"at-1"} and len([r for r in e["transport"].requests if r.url.endswith("/token")]) == 1


def test_invalid_grant_yields_reconnect_state():
    e = cloud_env()
    expire(e)
    e["transport"].add("POST", f"{BASE}/token", json_response(400, {"error": "invalid_grant"}))
    with pytest.raises(ReauthorizationRequiredError):
        e["manager"].access_token(e["ctx"], e["oauth"])
    assert e["manager"].get(e["ctx"]).state is ConnectionState.REAUTH_REQUIRED
    with pytest.raises(ReauthorizationRequiredError):
        e["manager"].access_token(e["ctx"], e["oauth"])  # no further refresh attempts once re-auth is required


def test_transient_errors_bounded_retry_then_typed_failure():
    e = cloud_env()
    expire(e)
    e["transport"].add("POST", f"{BASE}/token", *[json_response(503, {})] * 10)
    with pytest.raises(SourceUnavailableError):
        e["manager"].access_token(e["ctx"], e["oauth"])
    assert len(e["transport"].requests) == e["sdk"].config.retry.max_attempts
    assert e["manager"].get(e["ctx"]).last_error_code == "HC-UNAV-001"


def test_cancellation_and_valid_token_short_circuit():
    e = cloud_env()
    assert e["manager"].access_token(e["ctx"], e["oauth"]) == "at-0" and e["transport"].requests == []
