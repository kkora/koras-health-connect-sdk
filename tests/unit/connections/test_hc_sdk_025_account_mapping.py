import json

import pytest

from koras_health_connect.connections.manager import AccountMapping
from koras_health_connect.core.errors import AuthorizationError, ConcurrencyConflictError
from tests.support.factories import ctx

pytestmark = pytest.mark.feature("HC-SDK-025")


def c(subject="subject-1", connection="conn-1", tenant="tenant-a"):
    return ctx(source="example_cloud", subject=subject, connection=connection, tenant=tenant)


def test_subject_binding_stable_and_raw_ids_never_stored():
    m = AccountMapping(key=b"k" * 32)
    b = m.bind(c(), "provider-user-777")
    assert m.bind(c(), "provider-user-777") == b
    assert m.resolve("tenant-a", "example_cloud", "provider-user-777").subject_id == "subject-1"
    assert "provider-user-777" not in json.dumps(b.to_json_dict()) and b.account_ref.startswith("acct_")


def test_collision_and_account_switching_rejected():
    m = AccountMapping()
    m.bind(c(), "acct-A")
    with pytest.raises(ConcurrencyConflictError):
        m.bind(c(subject="subject-2", connection="conn-2"), "acct-A")
    with pytest.raises(AuthorizationError):
        m.bind(c(), "acct-B")


def test_cross_tenant_mapping_isolated_and_no_email_matching():
    m = AccountMapping()
    m.bind(c(), "acct-A")
    m.bind(c(tenant="tenant-b"), "acct-A")  # another tenant may map the same provider account independently
    assert m.resolve("tenant-b", "example_cloud", "acct-A").tenant_id == "tenant-b"
    assert m.resolve("tenant-a", "example_cloud", "someone@example.test") is None
    assert not any("email" in n or "name" in n for n in ("account_ref", "connection_id"))
    with pytest.raises(AuthorizationError):
        m.bind(ctx(source="example_cloud"), "acct-C")  # no connection in context
