import threading

import pytest

from koras_health_connect.abstractions.contracts import RecordScope
from koras_health_connect.core.errors import AuthorizationError, ScopeViolationError
from koras_health_connect.privacy.isolation import (
    ScopedStore,
    assert_same_scope,
    bind_record_scope,
    require_context,
    scoped_record_id,
)
from tests.support.factories import ctx

pytestmark = pytest.mark.feature("HC-SDK-071")


def test_missing_context_rejected():
    for bad in (None, {}, "tenant-a"):
        with pytest.raises(AuthorizationError):
            require_context(bad)


def test_cross_tenant_and_cross_subject_reads_isolated():
    store: ScopedStore[str] = ScopedStore()
    a, b, a2 = ctx(), ctx(tenant="tenant-b"), ctx(subject="subject-2")
    store.put(a, "rec", "A")
    assert store.get(b, "rec") is None and store.get(a2, "rec") is None
    assert store.get(a, "rec") == "A"
    assert list(store.items(b)) == [] and store.count(a) == 1
    assert store.delete(b, "rec") is False and store.get(a, "rec") == "A"
    assert store.delete_scope(a) == 1 and store.count(a) == 0
    assert "tenant" not in repr(store)


def test_forged_record_binding_rejected():
    with pytest.raises(ScopeViolationError):
        assert_same_scope(ctx(), RecordScope(tenant_id="tenant-b", subject_id="subject-1"))

    class Rec:
        scope = RecordScope(tenant_id="tenant-a", subject_id="other")

    with pytest.raises(ScopeViolationError):
        bind_record_scope(ctx(), Rec())
    with pytest.raises(AuthorizationError):
        bind_record_scope(ctx(), object())


def test_scoped_record_ids_deterministic_and_never_collide_across_scopes():
    s1 = RecordScope(tenant_id="t1", subject_id="s1")
    s2 = RecordScope(tenant_id="t2", subject_id="s1")
    assert scoped_record_id(s1, "synthetic", "r1") == scoped_record_id(s1, "synthetic", "r1")
    assert scoped_record_id(s1, "synthetic", "r1") != scoped_record_id(s2, "synthetic", "r1")
    assert scoped_record_id(s1, "synthetic", "r1", "1") != scoped_record_id(s1, "synthetic", "r1", "2")


def test_concurrent_scoped_writes_do_not_bleed():
    store: ScopedStore[int] = ScopedStore()
    contexts = [ctx(tenant=f"t{i}") for i in range(8)]

    def work(c):
        for n in range(200):
            store.put(c, f"k{n}", n)

    threads = [threading.Thread(target=work, args=(c,)) for c in contexts]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert all(store.count(c) == 200 for c in contexts)
