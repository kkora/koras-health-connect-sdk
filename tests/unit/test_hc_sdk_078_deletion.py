import pytest

from koras_health_connect.abstractions.contracts import DataCategory, Purpose
from koras_health_connect.core.errors import AuthorizationError, ConcurrencyConflictError
from koras_health_connect.privacy.audit import AuditLogger, InMemoryAuditSink
from koras_health_connect.privacy.deletion import (
    DeletionCoordinator,
    DeletionReceipt,
    DeletionStatus,
    ReceiptStatus,
)
from koras_health_connect.privacy.source_policy import PolicyRegistry
from tests.support.factories import ctx, grant, make_engine

pytestmark = pytest.mark.feature("HC-SDK-078")
DEL = {"purpose": Purpose.DELETION}


class Store:
    def __init__(self, name, outcomes):
        self.name = name
        self.outcomes = list(outcomes)
        self.calls = 0

    def delete(self, request):
        self.calls += 1
        status = self.outcomes.pop(0) if self.outcomes else ReceiptStatus.COMPLETED
        if status == "raise":
            raise RuntimeError("db down")
        return DeletionReceipt(
            component=self.name,
            status=status,
            deleted_count=1,
            evidence_ref="receipt" if status is ReceiptStatus.COMPLETED else None,
        )


def coord(*stores, upstream=None, registry=None):
    engine, *_ = make_engine(grant(), registry=registry)
    sink = InMemoryAuditSink()
    return DeletionCoordinator(engine, stores, audit=AuditLogger(sink), upstream=upstream), sink


def test_full_delete_complete_and_repeat_is_idempotent():
    s1, s2 = Store("records", []), Store("cache", [])
    c, sink = coord(s1, s2)
    st = c.request(ctx(**DEL), "req-00001", [DataCategory.ACTIVITY])
    assert st.status is DeletionStatus.COMPLETE and len(st.receipts) == 2
    again = c.request(ctx(**DEL), "req-00001", [DataCategory.ACTIVITY])
    assert again == st and s1.calls == 1
    assert len(sink.events()) == 2


def test_partial_failure_stays_incomplete_and_retry_completes():
    s1, s2 = Store("records", []), Store("cache", ["raise"])
    c, _ = coord(s1, s2)
    st = c.request(ctx(**DEL), "req-00002", [DataCategory.SLEEP])
    assert st.status is DeletionStatus.INCOMPLETE
    st2 = c.request(ctx(**DEL), "req-00002", [DataCategory.SLEEP])
    assert st2.status is DeletionStatus.COMPLETE and s1.calls == 1 and s2.calls == 2 and st2.attempts == 2


def test_receipt_without_evidence_or_wrong_component_is_not_complete():
    class NoEvidence(Store):
        def delete(self, request):
            return DeletionReceipt(component="records", status=ReceiptStatus.COMPLETED)

    class Liar(Store):
        def delete(self, request):
            return DeletionReceipt(component="other", status=ReceiptStatus.COMPLETED, evidence_ref="e")

    for store in (NoEvidence("records", []), Liar("records", [])):
        c, _ = coord(store)
        assert c.request(ctx(**DEL), "req-00003", [DataCategory.ACTIVITY]).status is DeletionStatus.INCOMPLETE


def test_wrong_scope_and_wrong_purpose():
    c, _ = coord(Store("records", []))
    with pytest.raises(AuthorizationError):
        c.request(ctx(), "req-00004", [DataCategory.ACTIVITY])
    c.request(ctx(**DEL), "req-00004", [DataCategory.ACTIVITY])
    assert c.status(ctx(tenant="tenant-b", **DEL), "req-00004") is None
    # Request IDs are scoped: another subject reusing the ID gets an independent request.
    other = c.request(ctx(subject="subject-2", **DEL), "req-00004", [DataCategory.ACTIVITY])
    assert other.request.subject_id == "subject-2"
    assert c.status(ctx(**DEL), "req-00004").request.subject_id == "subject-1"
    with pytest.raises(ConcurrencyConflictError):
        c.request(ctx(**DEL), "req-00004", [DataCategory.SLEEP])


def test_upstream_deletion_requires_policy_permission():
    class Upstream:
        def __init__(self):
            self.calls = 0

        def request_upstream_deletion(self, req):
            self.calls += 1
            return True

    up = Upstream()
    c, _ = coord(Store("records", []), upstream=up)
    st = c.request(ctx(**DEL), "req-00005", [DataCategory.ACTIVITY], upstream=True)
    assert st.upstream_status == "denied" and up.calls == 0 and st.status is DeletionStatus.INCOMPLETE
    reg = PolicyRegistry()
    base = reg.get("synthetic")
    allowed = PolicyRegistry([base.validated_copy(upstream_deletion_allowed=True, policy_version="up")])
    c2, _ = coord(Store("records", []), upstream=up, registry=allowed)
    st2 = c2.request(ctx(**DEL), "req-00006", [DataCategory.ACTIVITY], upstream=True)
    assert st2.upstream_status == "requested" and up.calls == 1 and st2.status is DeletionStatus.COMPLETE


def test_requires_handlers():
    engine, *_ = make_engine()
    with pytest.raises(ValueError):
        DeletionCoordinator(engine, [])


def test_empty_categories_rejected_and_concurrent_execution_serialized():
    import threading

    from pydantic import ValidationError

    c, _ = coord(Store("records", []))
    with pytest.raises(ValidationError):
        c.request(ctx(**DEL), "req-00007", [])
    gate = threading.Event()
    release = threading.Event()

    class Slow(Store):
        def delete(self, request):
            gate.set()
            release.wait(5)
            return super().delete(request)

    c2, _ = coord(Slow("records", []))
    t = threading.Thread(target=lambda: c2.request(ctx(**DEL), "req-00008", [DataCategory.ACTIVITY]))
    t.start()
    gate.wait(5)
    with pytest.raises(ConcurrencyConflictError):
        c2.request(ctx(**DEL), "req-00008", [DataCategory.ACTIVITY])
    release.set()
    t.join()
    assert c2.status(ctx(**DEL), "req-00008").status is DeletionStatus.COMPLETE
