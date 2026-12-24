import pytest
from pydantic import SecretStr

from koras_health_connect.authentication.tokens import ConnectionKey, TokenSet
from koras_health_connect.core.errors import ConcurrencyConflictError
from tests.unit.connections.cloud import cloud_env

pytestmark = pytest.mark.feature("HC-SDK-019")


def second(e, cid="conn-2"):
    cx = e["ctx"].model_copy(update={"connection_id": cid})
    e["tokens"].put(
        ConnectionKey.from_context(cx), TokenSet(access_token=SecretStr(f"at-{cid}"), scopes=frozenset({"x"}))
    )
    e["manager"].register(cx, consent_grant_id="g-cloud", consent_version=1)
    return cx


def test_connections_keep_separate_tokens_and_state():
    e = cloud_env()
    cx2 = second(e)
    assert [c.connection_id for c in e["manager"].list(e["ctx"])] == ["conn-1", "conn-2"]
    assert e["tokens"].get(ConnectionKey.from_context(cx2)).access_token.get_secret_value() == "at-conn-2"
    assert e["tokens"].get(ConnectionKey.from_context(e["ctx"])).access_token.get_secret_value() == "at-0"


def test_revoking_one_never_touches_the_other():
    e = cloud_env()
    cx2 = second(e)
    e["manager"].revoke(e["ctx"])
    assert e["manager"].get(cx2).state.value == "connected" and e["tokens"].get(ConnectionKey.from_context(cx2))


def test_duplicate_connection_rejected_and_other_subjects_invisible():
    e = cloud_env()
    with pytest.raises(ConcurrencyConflictError):
        e["manager"].register(e["ctx"])
    other = e["ctx"].model_copy(update={"subject_id": "subject-9"})
    assert e["manager"].list(other) == []


def test_parallel_failure_isolated():
    from koras_health_connect.core.errors import SourceUnavailableError

    e = cloud_env()
    cx2 = second(e)
    e["manager"].record_error(e["ctx"], SourceUnavailableError())
    assert e["manager"].get(cx2).last_error_code is None
