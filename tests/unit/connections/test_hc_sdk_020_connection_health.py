import json
import socket
from datetime import timedelta

import pytest

from koras_health_connect.connections.manager import ConnectionState
from koras_health_connect.core.errors import ReauthorizationRequiredError, SourceUnavailableError
from tests.unit.connections.cloud import cloud_env

pytestmark = pytest.mark.feature("HC-SDK-020")


def test_state_transitions_from_token_metadata():
    e = cloud_env()
    m, cx = e["manager"], e["ctx"]
    assert m.health(cx).state is ConnectionState.CONNECTED and m.health(cx).evidence == "token_metadata"
    e["clock"].advance(hours=2)
    assert m.health(cx).state is ConnectionState.EXPIRED
    m.record_error(cx, SourceUnavailableError())
    e["clock"].advance(hours=-2)
    assert m.health(cx).state is ConnectionState.UNAVAILABLE
    m.record_error(cx, ReauthorizationRequiredError())
    assert m.health(cx).state is ConnectionState.REAUTH_REQUIRED


def test_unknown_when_no_evidence_and_revoked_state():
    e = cloud_env()
    m, cx = e["manager"], e["ctx"]
    from koras_health_connect.authentication.tokens import ConnectionKey

    e["tokens"].delete(ConnectionKey.from_context(cx))
    assert m.health(cx).state is ConnectionState.UNKNOWN and m.health(cx).evidence == "none"
    m.revoke(cx)
    assert m.health(cx).state is ConnectionState.REVOKED


def test_no_network_and_no_secrets_in_diagnostics(monkeypatch):
    e = cloud_env()
    calls = []
    monkeypatch.setattr(socket.socket, "connect", lambda *a: calls.append(a))
    h = e["manager"].health(e["ctx"])
    blob = json.dumps(h.to_json_dict(), default=str)
    assert calls == [] and e["transport"].requests == [] and "at-0" not in blob and "rt-0" not in blob
    assert h.scopes_granted == 2 and h.has_refresh_token and h.token_expires_at - e["clock"].now() == timedelta(hours=1)
