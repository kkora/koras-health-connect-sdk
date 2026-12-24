"""Regressions for the Wave 3/4 independent review and the automated connection-manager review."""

import pytest

from koras_health_connect.authentication.tokens import ConnectionKey
from koras_health_connect.authentication.transport import json_response
from koras_health_connect.core.config import SDKConfig
from koras_health_connect.core.errors import ConcurrencyConflictError, PolicyDeniedError
from koras_health_connect.privacy.audit import AuditAction
from koras_health_connect.privacy.source_policy import SourcePolicy, SourceStatus, is_held
from tests.unit.connections.cloud import cloud_env
from tests.unit.connections.live import BASE, example_policy


@pytest.mark.feature("HC-SDK-021")
def test_revoked_connection_cannot_be_reregistered_only_reconnected():
    e = cloud_env()
    e["manager"].revoke(e["ctx"])
    with pytest.raises(ConcurrencyConflictError):
        e["manager"].register(e["ctx"], consent_grant_id="g-cloud", consent_version=0)
    assert e["manager"].get(e["ctx"]).state.value == "revoked"


@pytest.mark.feature("HC-SDK-024")
def test_local_revocation_is_persisted_before_the_upstream_call():
    e = cloud_env()
    seen = []

    def handler(_form):
        seen.append(e["manager"].get(e["ctx"]).state.value)
        return json_response(200, {})

    e["transport"].add("POST", f"{BASE}/revoke", handler, handler)
    conn = e["manager"].revoke(e["ctx"], oauth=e["oauth"], upstream=True)
    assert seen == ["revoked", "revoked"] and conn.upstream_revocation == "revoked"


@pytest.mark.feature("HC-SDK-024")
def test_every_credential_gets_a_revocation_attempt_even_after_a_failure():
    e = cloud_env()
    e["transport"].add("POST", f"{BASE}/revoke", json_response(503, {}), json_response(200, {}))
    conn = e["manager"].revoke(e["ctx"], oauth=e["oauth"], upstream=True)
    hints = [r.masked_form.get("token_type_hint") for r in e["transport"].requests]
    assert hints == ["refresh_token", "access_token"] and conn.upstream_revocation == "failed"


@pytest.mark.feature("HC-SDK-024")
def test_oauth_client_for_another_source_is_never_used_for_revocation():
    e = cloud_env()
    other = type("Other", (), {"config": e["oauth"].config.validated_copy(source_id="another_cloud")})()
    conn = e["manager"].revoke(e["ctx"], oauth=other, upstream=True)
    assert conn.upstream_revocation == "denied" and e["transport"].requests == []


@pytest.mark.feature("HC-SDK-024")
def test_consent_revocation_attempts_upstream_revocation_and_is_audited():
    e = cloud_env()
    e["transport"].add("POST", f"{BASE}/revoke", json_response(200, {}))
    e["manager"].register_revoker(e["oauth"])
    before = len(e["audit"].events)
    e["sdk"].revocation.revoke("tenant-a", "subject-1", "g-cloud")
    conn = e["manager"].get(e["ctx"])
    assert conn.state.value == "revoked" and conn.upstream_revocation == "revoked"
    assert e["tokens"].get(ConnectionKey.from_context(e["ctx"])) is None
    actions = [ev.action for ev in e["audit"].events[before:]]
    assert AuditAction.CONNECTION_CHANGED in actions


@pytest.mark.feature("HC-SDK-024")
def test_upstream_revocation_denied_when_live_access_is_not_permitted():
    e = cloud_env()
    e["sdk"].policies._policies["example_cloud"] = example_policy(live_access=False)  # test-only policy change
    e["manager"].register_revoker(e["oauth"])
    e["sdk"].revocation.revoke("tenant-a", "subject-1", "g-cloud")
    assert e["manager"].get(e["ctx"]).upstream_revocation == "denied"
    assert e["transport"].requests == []


@pytest.mark.feature("HC-SDK-016")
def test_recorded_requests_mask_every_non_public_field():
    e = cloud_env()
    e["transport"].add("POST", f"{BASE}/revoke", json_response(200, {}))
    e["manager"].revoke(e["ctx"], oauth=e["oauth"], upstream=True)
    for r in e["transport"].requests:
        assert r.masked_form["token"] == "***"
        assert "at-0" not in repr(r) and "rt-0" not in repr(r)


@pytest.mark.feature("HC-SDK-002")
@pytest.mark.feature("HC-SDK-007")
@pytest.mark.parametrize("source_id", ["stravaapi", "strava2", "oura2", "ouraring", "Strava.API", "oura_v2", "o-ura"])
def test_held_family_variants_are_held(source_id):
    if source_id == "o-ura":  # punctuation inside the name is normalized away too
        assert is_held(source_id)
        return
    assert is_held(source_id)
    with pytest.raises(ValueError):
        SDKConfig(enabled_live_providers=frozenset({source_id}))
    with pytest.raises(ValueError):
        SourcePolicy(
            source_id=source_id.lower().replace(".", "_"),
            policy_version="x",
            status=SourceStatus.APPROVED,
            approval_evidence_ref="none",
            live_access=True,
        )


def test_unrelated_sources_are_not_held():
    assert not any(is_held(s) for s in ("garmin", "polar", "whoop", "fitbit", "example_cloud"))


def _second_connection(e):
    from datetime import timedelta

    from pydantic import SecretStr

    from koras_health_connect.authentication.tokens import TokenSet

    ctx2 = e["ctx"].validated_copy(connection_id="conn-2")
    e["manager"].register(ctx2, consent_grant_id="g-cloud", consent_version=1)
    e["tokens"].put(
        ConnectionKey.from_context(ctx2),
        TokenSet(
            access_token=SecretStr("at-2"),
            refresh_token=SecretStr("rt-2"),
            scopes=frozenset({"activity.read"}),
            expires_at=e["clock"].now() + timedelta(hours=1),
        ),
    )
    return ctx2


@pytest.mark.feature("HC-SDK-024")
def test_consent_revocation_revokes_all_connections_locally_before_any_upstream_call():
    e = cloud_env()
    ctx2 = _second_connection(e)
    states = []

    def handler(_form):
        states.append({e["manager"].get(c).state.value for c in (e["ctx"], ctx2)})
        return json_response(200, {})

    e["transport"].add("POST", f"{BASE}/revoke", handler, handler)
    e["manager"].register_revoker(e["oauth"])
    e["sdk"].revocation.revoke("tenant-a", "subject-1", "g-cloud")
    assert states and all(s == {"revoked"} for s in states)
    assert {e["manager"].get(c).upstream_revocation for c in (e["ctx"], ctx2)} == {"revoked"}


@pytest.mark.feature("HC-SDK-024")
def test_failing_audit_sink_never_stops_sibling_revocation():
    e = cloud_env()
    ctx2 = _second_connection(e)

    def broken(_event):
        raise RuntimeError("sink down")

    e["audit"].append = broken
    with pytest.raises(PolicyDeniedError, match="HC-POL-005"):  # fail-closed audit error is still surfaced
        e["manager"]._on_consent_revoked("tenant-a", "subject-1", "example_cloud")
    for c in (e["ctx"], ctx2):
        assert e["manager"].get(c).state.value == "revoked"
        assert e["tokens"].get(ConnectionKey.from_context(c)) is None


@pytest.mark.feature("HC-SDK-024")
def test_failed_local_token_delete_still_revokes_upstream_and_marks_revoked():
    e = cloud_env()
    e["transport"].add("POST", f"{BASE}/revoke", json_response(200, {}))
    e["manager"].register_revoker(e["oauth"])

    def broken_delete(*_a, **_k):
        raise RuntimeError("store down")

    e["tokens"].delete = broken_delete
    with pytest.raises(RuntimeError):
        e["manager"]._on_consent_revoked("tenant-a", "subject-1", "example_cloud")
    conn = e["manager"].get(e["ctx"])
    assert conn.state.value == "revoked" and conn.upstream_revocation == "revoked"


# --- H2: the cloud adapter must never drop records while advancing the cursor ---
@pytest.mark.feature("HC-SDK-052")
def test_provider_ignoring_limit_fails_the_page_without_advancing():
    from koras_health_connect.abstractions.adapter import ReadQuery
    from koras_health_connect.abstractions.contracts import DataCategory
    from tests.unit.connections.cloud import API, item, page

    e = cloud_env()
    q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=2)
    e["transport"].add("GET", f"{API}/v1/activities", page([item(1), item(2), item(3)]))
    r = e["engine"].run(e["ctx"], q)
    assert r.status.value == "failed" and r.records_persisted == 0
    assert r.checkpoint_version is None  # nothing committed, so nothing is skipped on the next run


@pytest.mark.feature("HC-SDK-052")
def test_mapper_expansion_beyond_page_size_fails_instead_of_truncating():
    from koras_health_connect.abstractions.adapter import ReadQuery
    from koras_health_connect.abstractions.contracts import DataCategory
    from tests.unit.connections.cloud import API, item, mapper, page

    e = cloud_env()
    e["adapter"]._mapper = lambda raw, ctx: [*mapper(raw, ctx), *mapper({**raw, "id": raw["id"] + "-b"}, ctx)]
    q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=2)
    e["transport"].add("GET", f"{API}/v1/activities", page([item(1), item(2)], nxt="n2"))
    r = e["engine"].run(e["ctx"], q)
    assert r.status.value == "failed" and r.records_persisted == 0 and r.checkpoint_version is None


# --- T1: token response parsing, forced refresh and pending-state hygiene ---
def _oauth_env():
    from tests.unit.connections.live import grant_connection, live_sdk

    sdk, verifier, tokens, transport, oauth, clock, sink = live_sdk()
    grant_connection(sdk, verifier)
    return sdk, tokens, transport, oauth, clock


def _complete_with(body):
    from tests.support.factories import ctx

    sdk, tokens, transport, oauth, clock = _oauth_env()
    req = oauth.begin(ctx(source="example_cloud"), "conn-1")
    transport.add("POST", f"{BASE}/token", json_response(200, body))
    key = oauth.complete(
        ctx(source="example_cloud"), state=req.state, redirect_uri="https://consumer.test/callback", code="c"
    )
    return tokens.get(key), clock


@pytest.mark.feature("HC-SDK-016")
def test_string_expires_in_and_comma_delimited_scope_are_understood():
    from datetime import timedelta

    ts, clock = _complete_with(
        {"access_token": "a", "token_type": "Bearer", "expires_in": "3600", "scope": "activity.read,sleep.read"}
    )
    assert ts.expires_at == clock.now() + timedelta(seconds=3600)
    assert ts.scopes == frozenset({"activity.read", "sleep.read"})


@pytest.mark.feature("HC-SDK-016")
@pytest.mark.parametrize("bad", ["soon", -5, 0, True, "1e9", [3600]])
def test_invalid_expires_in_is_rejected_not_treated_as_never_expiring(bad):
    from koras_health_connect.core.errors import ContractValidationError

    with pytest.raises(ContractValidationError):
        _complete_with({"access_token": "a", "token_type": "Bearer", "expires_in": bad})


@pytest.mark.feature("HC-SDK-016")
def test_abandoned_authorization_states_are_purged():
    from tests.support.factories import ctx

    sdk, tokens, transport, oauth, clock = _oauth_env()
    for _ in range(3):
        oauth.begin(ctx(source="example_cloud"), "conn-1")
    clock.advance(seconds=601)
    oauth.begin(ctx(source="example_cloud"), "conn-1")
    assert oauth.pending_count() == 1


@pytest.mark.feature("HC-SDK-017")
def test_provider_401_forces_exactly_one_refresh_of_an_unexpired_token():
    from koras_health_connect.abstractions.adapter import ReadQuery
    from koras_health_connect.abstractions.contracts import DataCategory
    from tests.unit.connections.cloud import API, item, page
    from tests.unit.connections.live import token_ok

    e = cloud_env()  # the stored token has not expired
    e["transport"].add("GET", f"{API}/v1/activities", json_response(401, {}), page([item(1)]))
    e["transport"].add("POST", f"{BASE}/token", token_ok(access="at-new"))
    r = e["engine"].run(e["ctx"], ReadQuery(categories=frozenset({DataCategory.ACTIVITY})))
    assert r.status.value == "completed" and r.records_persisted == 1
    refreshes = [x for x in e["transport"].requests if x.url == f"{BASE}/token"]
    assert len(refreshes) == 1
    assert e["tokens"].get(ConnectionKey.from_context(e["ctx"])).access_token.get_secret_value() == "at-new"


@pytest.mark.feature("HC-SDK-017")
def test_rejected_token_already_replaced_is_not_refreshed_again():
    from tests.unit.connections.live import token_ok

    e = cloud_env()
    e["transport"].add("POST", f"{BASE}/token", token_ok(access="at-new"))
    first = e["manager"].access_token(e["ctx"], e["oauth"], rejected_token="at-0")
    second = e["manager"].access_token(e["ctx"], e["oauth"], rejected_token="at-0")  # stale rejection
    assert first == second == "at-new"
    assert len([x for x in e["transport"].requests if x.url == f"{BASE}/token"]) == 1


# --- W2: physically impossible values are invalid, not VALID ---
@pytest.mark.feature("HC-SDK-069")
@pytest.mark.parametrize(
    ("metric", "value", "unit", "method"),
    [
        ("vo2_max", -3, "mL/kg/min", "lab"),
        ("vo2_max", 400, "mL/kg/min", "lab"),
        ("active_energy", -500, "kcal", None),
        ("daily_distance", -10, "m", None),
        ("active_minutes", 2000, "min", None),
        ("floors", -1, "count", None),
    ],
)
def test_impossible_wellness_values_are_invalid(metric, value, unit, method):
    from tests.unit.metrics.w3_helpers import codes, obs, status

    record = obs(metric, value, unit, rid="bad", method=method)
    assert status(record) == "invalid" and "OUT_OF_RANGE" in codes(record)


@pytest.mark.feature("HC-SDK-016")
def test_one_context_cannot_exhaust_pending_flows_for_others():
    from tests.support.factories import ctx

    sdk, tokens, transport, oauth, clock = _oauth_env()
    first = oauth.begin(ctx(source="example_cloud"), "conn-1")
    for _ in range(oauth.MAX_PENDING_PER_CONTEXT + 3):
        oauth.begin(ctx(source="example_cloud"), "conn-1")
    assert oauth.pending_count() == oauth.MAX_PENDING_PER_CONTEXT  # only its own oldest flows were displaced
    from koras_health_connect.core.errors import AuthorizationError

    with pytest.raises(AuthorizationError):
        oauth.complete(
            ctx(source="example_cloud"), state=first.state, redirect_uri="https://consumer.test/callback", code="c"
        )


@pytest.mark.feature("HC-SDK-017")
def test_token_provider_remembers_digests_only_and_forgets_them_on_revocation():
    e = cloud_env()
    provide = e["manager"].token_provider(e["oauth"])
    token = provide(e["ctx"], False)
    remembered = list(e["manager"]._issued.values())
    assert remembered and token not in remembered and all(len(d) == 64 for d in remembered)
    e["manager"].revoke(e["ctx"])
    assert e["manager"]._issued == {}


@pytest.mark.feature("HC-SDK-016")
def test_pending_flow_quota_cannot_be_bypassed_by_varying_connection_ids():
    from tests.support.factories import ctx

    sdk, tokens, transport, oauth, clock = _oauth_env()
    for i in range(oauth.MAX_PENDING_PER_CONTEXT * 3):
        oauth.begin(ctx(source="example_cloud"), f"conn-{i}")
    assert oauth.pending_count() == oauth.MAX_PENDING_PER_CONTEXT


@pytest.mark.feature("HC-SDK-014")
def test_csv_scale_and_context_only_for_single_metric_wellness_mappings():
    from pydantic import ValidationError

    from koras_health_connect.file_import.tabular.csv_import import ColumnMapping, ColumnSpec
    from koras_health_connect.models import ScoreScale

    scale = ScoreScale(minimum=0, maximum=100, label="vendor")
    base = {"record_type": "wellness", "start_column": "t", "fields": {"value": ColumnSpec(column="v", unit="score")}}
    ColumnMapping(**base, constant_metric="recovery_score", scale=scale, context={"window": "overnight"})
    with pytest.raises(ValidationError):  # the metric varies per row: one scale cannot describe every row
        ColumnMapping(
            **{**base, "fields": {**base["fields"], "metric": ColumnSpec(column="m")}}, constant_metric="x", scale=scale
        )
    with pytest.raises(ValidationError):  # invalid context keys fail the mapping, not every row
        ColumnMapping(**base, constant_metric="recovery_score", context={"Bad Key": "x"})


# --- final review: revoke() is fail-safe; concurrent 401s refresh once ---
@pytest.mark.feature("HC-SDK-024")
def test_revoke_marks_revoked_even_when_the_token_store_fails():
    e = cloud_env()

    def broken_delete(*_a, **_k):
        raise OSError("store down")

    e["tokens"].delete = broken_delete
    with pytest.raises(OSError):
        e["manager"].revoke(e["ctx"])
    assert e["manager"].get(e["ctx"]).state.value == "revoked"
    from koras_health_connect.core.errors import ReauthorizationRequiredError

    with pytest.raises(ReauthorizationRequiredError):
        e["manager"].access_token(e["ctx"], e["oauth"])


@pytest.mark.feature("HC-SDK-017")
def test_two_callers_rejected_on_the_same_token_refresh_once():
    import threading

    from tests.unit.connections.live import token_ok

    e = cloud_env()
    e["transport"].add("POST", f"{BASE}/token", token_ok(access="at-1"), token_ok(access="at-2"))
    provide = e["manager"].token_provider(e["oauth"])
    got, barrier = {}, threading.Barrier(2)

    def caller(name):
        provide(e["ctx"], False)  # both receive at-0
        barrier.wait()
        if name == "b":
            barrier_b.wait()
        got[name] = provide(e["ctx"], True)  # both were rejected on at-0
        if name == "a":
            barrier_b.wait()

    barrier_b = threading.Barrier(2)
    threads = [threading.Thread(target=caller, args=(n,)) for n in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(5)
    assert got == {"a": "at-1", "b": "at-1"}
    assert len([x for x in e["transport"].requests if x.url == f"{BASE}/token"]) == 1


@pytest.mark.feature("HC-SDK-024")
def test_token_left_behind_by_a_failed_delete_is_never_served():
    e = cloud_env()
    real_delete = e["tokens"].delete

    def broken_delete(*_a, **_k):
        raise OSError("store down")

    e["tokens"].delete = broken_delete
    with pytest.raises(OSError):
        e["manager"].revoke(e["ctx"])
    e["tokens"].delete = real_delete
    assert e["tokens"].get(ConnectionKey.from_context(e["ctx"])) is not None  # the token survived the failure
    from koras_health_connect.core.errors import ReauthorizationRequiredError

    with pytest.raises(ReauthorizationRequiredError):
        e["manager"].access_token(e["ctx"], e["oauth"], rejected_token="at-0")  # even on the forced path
