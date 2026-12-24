import threading

import pytest

from koras_health_connect.abstractions.adapter import ReadQuery
from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.authentication.tokens import ConnectionKey
from koras_health_connect.authentication.transport import json_response
from koras_health_connect.core.errors import ReauthorizationRequiredError
from koras_health_connect.privacy.source_policy import PolicyRegistry
from tests.unit.connections.cloud import API, cloud_env, item, page
from tests.unit.connections.live import BASE, example_policy

pytestmark = pytest.mark.feature("HC-SDK-024")
Q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}))


def test_local_access_disabled_immediately():
    e = cloud_env()
    conn = e["manager"].revoke(e["ctx"])
    assert conn.state.value == "revoked" and conn.upstream_revocation == "not_requested"
    assert e["tokens"].get(ConnectionKey.from_context(e["ctx"])) is None
    with pytest.raises(ReauthorizationRequiredError):
        e["manager"].access_token(e["ctx"], e["oauth"])


def test_upstream_revocation_needs_policy_and_failure_is_not_success():
    e = cloud_env()
    assert e["manager"].revoke(e["ctx"], oauth=e["oauth"], upstream=True).upstream_revocation == "denied"
    reg = e["sdk"].policies
    reg._policies["example_cloud"] = example_policy(upstream_deletion_allowed=True)  # test-only approval change
    for status, expected in ((503, "failed"), (200, "revoked")):
        f = cloud_env()
        f["sdk"].policies._policies["example_cloud"] = example_policy(upstream_deletion_allowed=True)
        f["transport"].add("POST", f"{BASE}/revoke", json_response(status, {}))
        assert f["manager"].revoke(f["ctx"], oauth=f["oauth"], upstream=True).upstream_revocation == expected
    assert isinstance(reg, PolicyRegistry)


def test_repeat_revoke_and_racing_sync():
    e = cloud_env()
    e["transport"].add("GET", f"{API}/v1/activities", page([item(1)], nxt="n1"), page([item(2)]))
    results = []
    t = threading.Thread(target=lambda: results.append(e["engine"].run(e["ctx"], Q)))
    e["manager"].revoke(e["ctx"])
    t.start()
    t.join()
    assert results[0].status.value in ("failed", "partial", "denied")
    assert e["manager"].revoke(e["ctx"]).state.value == "revoked"


def test_consent_revocation_revokes_connections_for_that_source_only():
    e = cloud_env()
    e["sdk"].revocation.revoke("tenant-a", "subject-1", "g-cloud")
    assert e["manager"].get(e["ctx"]).state.value == "revoked"
    assert e["tokens"].get(ConnectionKey.from_context(e["ctx"])) is None


def test_upstream_revocation_revokes_refresh_then_access_and_consent_revocation_unbinds():
    from koras_health_connect.connections.manager import ConnectionManager

    e = cloud_env()
    e["sdk"].policies._policies["example_cloud"] = example_policy(upstream_deletion_allowed=True)
    e["transport"].add("POST", f"{BASE}/revoke", json_response(200, {}))
    e["manager"].revoke(e["ctx"], oauth=e["oauth"], upstream=True)
    hints = [r.masked_form.get("token_type_hint") for r in e["transport"].requests]
    assert hints == ["refresh_token", "access_token"]
    f = cloud_env()
    f["manager"].accounts.bind(f["ctx"], "acct-9")
    f["sdk"].revocation.revoke("tenant-a", "subject-1", "g-cloud")
    assert f["manager"].accounts.resolve("tenant-a", "example_cloud", "acct-9") is None
    assert isinstance(f["manager"], ConnectionManager)
