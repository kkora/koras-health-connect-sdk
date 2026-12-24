from koras_health_connect.abstractions.adapter import ReadQuery
from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.synchronization.checkpoint import InMemoryCheckpointStore, InMemoryRecordSink
from koras_health_connect.synchronization.engine import SyncEngine
from koras_health_connect.synchronization.retry import RetryPolicy
from tests.support.factories import synthetic_sdk

ACT = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=4)


def no_sleep(seconds, cancel):
    return cancel.cancelled


def engine(categories=None, **adapter_kw):
    sdk, verifier, adapter, clock = synthetic_sdk(categories=categories, **adapter_kw)
    sink, store = InMemoryRecordSink(), InMemoryCheckpointStore()
    eng = SyncEngine(sdk, sink, store, retry=RetryPolicy(sdk.config.retry, sleeper=no_sleep))
    return eng, sink, store, sdk, adapter
