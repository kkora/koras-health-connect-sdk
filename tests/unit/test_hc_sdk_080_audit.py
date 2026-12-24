import json

import pytest
from tests.support.factories import ctx, grant, make_engine

from koras_health_connect.abstractions.contracts import DataCategory, OperationOutcome
from koras_health_connect.core.errors import PolicyDeniedError
from koras_health_connect.privacy.audit import AuditAction, AuditLogger, InMemoryAuditSink

pytestmark = pytest.mark.feature("HC-SDK-080")


def test_events_minimal_redacted_and_ordered():
    engine, *_ = make_engine(grant())
    sink = InMemoryAuditSink()
    log = AuditLogger(sink, key=b"a" * 32)
    from koras_health_connect.abstractions.contracts import Operation

    d = engine.decide(ctx(), Operation.STORE, [DataCategory.ACTIVITY])
    log.record(ctx(), AuditAction.POLICY_DECISION, OperationOutcome.SUCCESS, decision=d)
    log.record(ctx(), AuditAction.RECORDS_PERSISTED, OperationOutcome.SUCCESS, record_count=3)
    events = sink.events()
    assert [e.sequence for e in events] == [1, 2]
    blob = json.dumps([e.to_json_dict() for e in events])
    assert "tenant-a" not in blob and "subject-1" not in blob
    assert events[0].policy_version == d.policy_version and events[0].decision_id == d.decision_id


def test_required_sink_failure_blocks_operation():
    class Down:
        def append(self, e):
            raise OSError("disk full")

    with pytest.raises(PolicyDeniedError) as ei:
        AuditLogger(Down()).record(ctx(), AuditAction.EXPORT, OperationOutcome.SUCCESS)
    assert ei.value.code == "HC-POL-005"
    with pytest.raises(PolicyDeniedError):
        AuditLogger(None).record(ctx(), AuditAction.EXPORT, OperationOutcome.SUCCESS)
    assert AuditLogger(Down(), required=False).record(ctx(), AuditAction.EXPORT, OperationOutcome.SUCCESS) is None


def test_cross_context_filtering_by_pseudonymous_scope_ref():
    sink = InMemoryAuditSink()
    log = AuditLogger(sink, key=b"k" * 32)
    log.record(ctx(), AuditAction.EXPORT, OperationOutcome.SUCCESS)
    log.record(ctx(tenant="tenant-b"), AuditAction.EXPORT, OperationOutcome.SUCCESS)
    ref = log.scope_ref(ctx())
    assert len(sink.events(ref)) == 1 and ref.startswith("sr_")
    assert AuditLogger(sink, key=b"z" * 32).scope_ref(ctx()) != ref
    with pytest.raises(ValueError):
        AuditLogger(sink, key=b"short")


def test_unknown_error_codes_normalized():
    sink = InMemoryAuditSink()
    e = AuditLogger(sink).record(ctx(), AuditAction.EXPORT, OperationOutcome.FAILED, error_code="raw provider text")
    assert e.error_code == "HC-SYS-001"
