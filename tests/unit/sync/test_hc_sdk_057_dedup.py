import pytest

from koras_health_connect.abstractions.contracts import RecordScope
from koras_health_connect.models import ActivityRecord, SportType, measure
from koras_health_connect.synchronization.dedup import DedupIndex, record_digest
from tests.support.factories import ctx
from tests.support.records import envelope, interval
from tests.unit.sync.helpers import ACT, engine

pytestmark = pytest.mark.feature("HC-SDK-057")


def act(rid, source="synthetic", start=0, secs=1800, km=5.0, sport=SportType.RUNNING, scope=None, **kw):
    e = envelope(rid, source=source, interval=interval(start, start + secs), **({"scope": scope} if scope else {}))
    return ActivityRecord(**e, sport=sport, elapsed_time=measure(secs, "s"), distance=measure(km, "km"), **kw)


def test_exact_retries_do_not_duplicate():
    eng, sink, store, sdk, _ = engine(days=6)
    first = eng.run(ctx(), ACT)
    second = eng.run(ctx(), ACT, resume=False)
    assert first.records_persisted == 6 and second.records_persisted == 0 and second.duplicates_skipped == 6
    assert sink.count(ctx().scope) == 6


def test_digest_ignores_ingestion_metadata():
    a = act("a")
    b = a.validated_copy(
        provenance=a.provenance.validated_copy(ingested_at=a.provenance.ingested_at.replace(year=2027))
    )
    assert record_digest(a) == record_digest(b)


def test_cross_source_candidates_are_conservative_and_non_destructive():
    idx = DedupIndex()
    idx.commit(ctx(source="file.gpx"), [act("g", source="file.gpx", start=30, secs=1810, km=5.05)])
    cands = idx.candidates(ctx(), act("s"))
    assert len(cands) == 1 and cands[0].score == 1.0 and cands[0].candidate_source_id == "file.gpx"
    assert idx.candidates(ctx(), act("x", start=600)) == []  # outside time window
    assert idx.candidates(ctx(), act("y", km=7)) == []  # distance differs
    assert idx.candidates(ctx(), act("z", sport=SportType.CYCLING)) == []  # different family
    assert not idx.is_exact_duplicate(ctx(), act("s"))


def test_same_source_and_cross_tenant_never_compared():
    idx = DedupIndex()
    other = RecordScope(tenant_id="tenant-b", subject_id="subject-1")
    idx.commit(ctx(tenant="tenant-b"), [act("g", source="file.gpx", scope=other)])
    assert idx.candidates(ctx(), act("s")) == []
    idx.commit(ctx(), [act("s1")])
    assert idx.candidates(ctx(), act("s2")) == []  # same source → not a cross-source candidate


def test_collision_of_identity_with_different_content_is_not_a_duplicate():
    idx = DedupIndex()
    a = act("same", km=5)
    idx.commit(ctx(), [a])
    changed = a.validated_copy(distance=measure(9, "km"))
    assert not idx.is_exact_duplicate(ctx(), changed) and idx.lookup(ctx(), changed) is not None
