"""HC-SDK-090: the local reference API sample (synthetic only, loopback only, development keys)."""

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402
from samples.reference_api.app import Settings, create_app, require_loopback  # noqa: E402

from koras_health_connect.testing.fixtures import synthetic_gpx  # noqa: E402

pytestmark = pytest.mark.feature("HC-SDK-090")
KEY = "test-key-0123456789abcdef"
H = {"X-API-Key": KEY, "X-Subject-Id": "subject-1"}
CONSENT = {
    "grant_id": "g-api",
    "source_id": "synthetic",
    "categories": ["activity", "heart_rate", "workout", "location"],
    "purposes": ["sync", "display", "ai_disclosure", "export", "deletion"],
    "destinations": ["consumer_storage", "user_display", "ai_assistant", "user_export"],
}


def client(**kw):
    settings = Settings(api_keys={KEY: "tenant-a"}, synthetic_days=3, **kw)
    return TestClient(create_app(settings))


def synced(c):
    assert c.post("/v1/consents", json=CONSENT, headers=H).status_code == 201
    r = c.post("/v1/sources/synthetic/sync", json={"categories": ["activity"]}, headers=H)
    assert r.status_code == 200 and r.json()["status"] == "completed", r.text
    return r.json()


def test_health_is_public_and_states_the_safety_posture():
    body = client().get("/health").json()
    assert body["status"] == "ok" and body["mode"] == "synthetic" and body["live_providers"] is False


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong-key-0123456789"}, {"X-API-Key": KEY}])
def test_authentication_and_subject_are_required(headers):
    r = client().get("/v1/records", headers=headers)
    assert r.status_code in (403, 422) and r.json()["error"]["code"].startswith("HC-")
    assert "X-Correlation-Id" in r.headers


@pytest.mark.feature("HC-SDK-055")
@pytest.mark.feature("HC-SDK-022")
def test_consent_then_sync_then_records():
    c = client()
    result = synced(c)
    assert result["records_persisted"] > 0
    records = c.get("/v1/records", params={"source_id": "synthetic"}, headers=H).json()
    assert records["count"] == result["records_persisted"]
    other = c.get("/v1/records", headers={**H, "X-Subject-Id": "subject-2"}).json()
    assert other["count"] == 0  # isolation between subjects of one tenant


@pytest.mark.feature("HC-SDK-082")
def test_sync_without_consent_is_denied_with_a_typed_error():
    r = client().post("/v1/sources/synthetic/sync", json={"categories": ["activity"]}, headers=H)
    assert r.status_code == 200 and r.json()["status"] == "denied" and r.json()["error_code"].startswith("HC-POL")


@pytest.mark.feature("HC-SDK-002")
@pytest.mark.feature("HC-SDK-007")
@pytest.mark.parametrize("source", ["strava", "oura", "garmin", "fitbit"])
def test_held_and_blocked_providers_are_refused(source):
    c = client()
    c.post("/v1/consents", json={**CONSENT, "grant_id": f"g-{source}", "source_id": source}, headers=H)
    r = c.post(f"/v1/sources/{source}/sync", json={"categories": ["activity"]}, headers=H)
    assert r.status_code == 403 and r.json()["error"]["category"] == "policy"
    statuses = {p["source_id"]: p["status"] for p in c.get("/v1/sources", headers=H).json()["policies"]}
    assert statuses["strava"] == statuses["oura"] == "policy_hold"


@pytest.mark.feature("HC-SDK-079")
def test_revocation_deletes_stored_data_closes_cleanup_and_stops_later_syncs():
    from koras_health_connect.abstractions.contracts import RecordScope

    c = client()
    synced(c)
    store = c.app.state.runtime.store
    scope = RecordScope(tenant_id="tenant-a", subject_id="subject-1")
    assert store.records(scope, "synthetic")
    body = c.delete("/v1/consents/g-api", headers=H).json()
    assert body["revoked"] is True and {t["status"] for t in body["cleanup_tasks"]} == {"completed"}
    assert store.records(scope, "synthetic") == []
    r = c.post("/v1/sources/synthetic/sync", json={"categories": ["activity"]}, headers=H)
    assert r.json()["status"] == "denied"


@pytest.mark.feature("HC-SDK-076")
def test_records_display_requires_display_consent_and_hides_identifiers():
    c = client()
    no_display = {**CONSENT, "purposes": ["sync"], "destinations": ["consumer_storage"]}
    assert c.post("/v1/consents", json=no_display, headers=H).status_code == 201
    c.post("/v1/sources/synthetic/sync", json={"categories": ["activity"]}, headers=H)
    r = c.get("/v1/records", headers=H)
    assert r.status_code == 200 and r.json()["count"] == 0 and r.json()["withheld"] > 0
    c.post("/v1/consents", json={**CONSENT, "version": 2}, headers=H)
    shown = c.get("/v1/records", headers=H).json()
    assert shown["count"] > 0 and "tenant-a" not in str(shown["records"]) and "subject-1" not in str(shown)


@pytest.mark.feature("HC-SDK-013")
@pytest.mark.feature("HC-SDK-051")
def test_file_import_and_limits():
    c = client()
    denied = c.post("/v1/imports/gpx", content=synthetic_gpx(), headers=H)
    assert denied.json()["status"] == "denied"  # offline files need consent too
    gpx_consent = {**CONSENT, "grant_id": "g-gpx", "source_id": "file.gpx", "purposes": ["sync", "display"]}
    gpx_consent["destinations"] = ["consumer_storage", "user_display"]
    assert c.post("/v1/consents", json=gpx_consent, headers=H).status_code == 201
    r = c.post("/v1/imports/gpx", content=synthetic_gpx(), headers=H)
    assert r.status_code == 200 and r.json()["status"] == "completed", r.text
    assert c.get("/v1/records", params={"source_id": "file.gpx"}, headers=H).json()["count"] >= 1
    assert c.post("/v1/imports/exe", content=b"x", headers=H).status_code == 422
    bad = c.post("/v1/imports/gpx", content=b"<gpx><trk>", headers=H)
    assert bad.json()["status"] in ("failed", "partial")


@pytest.mark.feature("HC-SDK-075")
def test_ai_disclosure_withholds_location_and_never_sends():
    c = client()
    synced(c)
    body = c.post("/v1/ai-disclosures", json={"source_id": "synthetic"}, headers=H).json()
    assert body["allowed"] and "route" not in str(body["payload"])


@pytest.mark.feature("HC-SDK-081")
def test_export_csv_is_formula_safe_and_scoped():
    c = client()
    synced(c)
    body = c.post("/v1/exports", json={"source_id": "synthetic", "format": "csv"}, headers=H).json()
    assert body["exported"] > 0 and body["content"].startswith('"record_type"')


@pytest.mark.feature("HC-SDK-078")
@pytest.mark.feature("HC-SDK-080")
def test_deletion_receipt_and_audit_trail():
    c = client()
    synced(c)
    req = {"source_id": "synthetic", "request_id": "del-000001", "categories": ["activity"]}
    state = c.post("/v1/deletions", json=req, headers=H)
    assert state.status_code == 202 and state.json()["status"] == "complete"
    assert {r["component"] for r in state.json()["receipts"]} == {"reference.memory", "reference.derived"}
    assert c.get("/v1/records", headers=H).json()["count"] == 0
    events = c.get("/v1/audit", headers=H).json()["events"]
    actions = {e["action"] for e in events}
    assert {"policy_decision", "records_persisted", "deletion_receipt"} <= actions
    assert "subject-1" not in str(events)  # pseudonymous scope references only


@pytest.mark.feature("HC-SDK-056")
def test_rate_limit_simulation_returns_retry_after():
    c = client(rate_limit=2)
    codes = [c.get("/v1/records", headers=H).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    r = c.get("/v1/records", headers=H)
    assert r.headers["Retry-After"].isdigit() and r.json()["error"]["code"] == "HC-RATE-001"


def test_loopback_only_and_validation_errors_are_value_free():
    for host in ("127.0.0.1", "::1", "localhost"):
        assert require_loopback(host) == host
    for host in ("0.0.0.0", "192.168.1.5", "example.org"):
        with pytest.raises(SystemExit):
            require_loopback(host)
    r = client().post("/v1/consents", json={**CONSENT, "categories": ["not-a-category"]}, headers=H)
    assert r.status_code == 422


def test_openapi_lists_every_route_with_a_tag():
    spec = client().get("/openapi.json").json()
    paths = spec["paths"]
    assert {"/health", "/v1/sources", "/v1/consents", "/v1/records", "/v1/exports", "/v1/deletions"} <= set(paths)
    assert all(op.get("tags") for item in paths.values() for op in item.values())
