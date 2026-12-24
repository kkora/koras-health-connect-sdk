import threading
from datetime import UTC, datetime

import pytest

from koras_health_connect.abstractions.adapter import OpaqueCursor
from koras_health_connect.abstractions.contracts import RecordScope
from koras_health_connect.core.errors import IntegrityError
from koras_health_connect.models import ActivityRecord
from koras_health_connect.synchronization.checkpoint import (
    Checkpoint,
    CheckpointKey,
    CheckpointStatus,
    DurableAck,
    InMemoryCheckpointStore,
    InMemoryRecordSink,
    RecordBatch,
    query_fingerprint,
    validate_ack,
)
from tests.support.factories import ctx
from tests.support.records import envelope
from tests.unit.sync.helpers import ACT

pytestmark = pytest.mark.feature("HC-SDK-060")
NOW = datetime(2026, 6, 1, tzinfo=UTC)


def key(**kw):
    return CheckpointKey.for_query(ctx(**kw), ACT)


def cp(k, version, status=CheckpointStatus.ACTIVE):
    return Checkpoint(key=k, version=version, cursor=OpaqueCursor(value="c"), status=status, committed_at=NOW)


def test_key_scoped_by_tenant_subject_source_connection_query_and_schema():
    base = key()
    assert base != key(tenant="tenant-b") and base != key(subject="subject-2") and base != key(connection="c1")
    other_q = CheckpointKey.for_query(ctx(), ACT.model_copy(update={"page_size": 9}))
    assert other_q.query_fingerprint == base.query_fingerprint  # page size/cursor are not part of the query identity
    assert query_fingerprint("synthetic", ACT, extra="window-2") != base.query_fingerprint
    assert base.matches(ctx()) and not base.matches(ctx(tenant="tenant-b"))
    assert len(base.storage_key()) == 64 and base.storage_key() != key(tenant="tenant-b").storage_key()


def test_compare_and_set_semantics_and_concurrency():
    store, k = InMemoryCheckpointStore(), key()
    assert store.compare_and_set(k, None, cp(k, 1))
    assert not store.compare_and_set(k, None, cp(k, 1))  # already exists
    assert not store.compare_and_set(k, 1, cp(k, 3))  # version must step by one
    with pytest.raises(IntegrityError):
        store.compare_and_set(k, 1, cp(key(tenant="tenant-b"), 2))
    wins = []

    def attempt():
        wins.append(store.compare_and_set(k, 1, cp(k, 2)))

    threads = [threading.Thread(target=attempt) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert wins.count(True) == 1 and store.get(k).version == 2


def batch():
    return RecordBatch(
        scope=RecordScope(tenant_id="tenant-a", subject_id="subject-1"),
        source_id="synthetic",
        records=(ActivityRecord(**envelope("a")), ActivityRecord(**envelope("b"))),
    )


@pytest.mark.parametrize("mode", ["failure", "drop_one", "wrong_batch", "wrong_scope"])
def test_invalid_acks_rejected(mode):
    sink = InMemoryRecordSink()
    sink.ack_mode = mode
    b = batch()
    with pytest.raises(IntegrityError) as ei:
        validate_ack(b, sink.persist(b))
    assert ei.value.code == "HC-INT-002"


def test_valid_ack_and_non_ack_object():
    sink, b = InMemoryRecordSink(), batch()
    assert validate_ack(b, sink.persist(b)).persisted_count == 2
    with pytest.raises(IntegrityError):
        validate_ack(b, {"success": True})
    with pytest.raises(IntegrityError):
        validate_ack(b, DurableAck(batch_id=b.batch_id, tenant_id="tenant-a", subject_id="subject-1", success=True))


def test_checkpoint_contains_no_tokens_or_values_and_cursor_opaque():
    c = cp(key(), 1)
    assert "OpaqueCursor([opaque])" in repr(c) and "value='c'" not in repr(c)
