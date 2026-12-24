import pytest

from koras_health_connect.core.errors import NotFoundError, PolicyDeniedError
from koras_health_connect.models import ActivityRecord, measure
from koras_health_connect.synchronization.conflict import (
    ConflictKind,
    ConflictPolicy,
    ConflictRegistry,
    ConflictStatus,
    ResolutionMode,
    differing_fields,
)
from koras_health_connect.synchronization.dedup import leaf_digests
from tests.support.factories import ctx
from tests.support.records import envelope
from tests.unit.sync.helpers import ACT, engine

pytestmark = pytest.mark.feature("HC-SDK-058")


def test_same_identity_different_content_kept_visible_not_overwritten():
    eng, sink, store, sdk, adapter = engine(days=3)
    eng.run(ctx(), ACT)
    original = {r.record_id: r for r in sink.records(ctx().scope)}
    changed = next(iter(original.values()))
    tampered = changed.validated_copy(distance=measure(42, "km"))
    accepted, _ = eng._prepare(ctx(), [tampered], dict.fromkeys(("rejected", "dups", "conflicts", "cands"), 0))
    assert accepted == []
    (c,) = eng.conflicts.list(ctx())
    assert c.kind is ConflictKind.SAME_IDENTITY_DIFFERENT_CONTENT and c.status is ConflictStatus.UNRESOLVED
    assert "distance.value" in c.differing_fields and "42" not in str(c.to_json_dict())
    assert sink.records(ctx().scope) == list(original.values())


def test_differing_fields_value_free_and_deterministic():
    a = ActivityRecord(**envelope("a", distance=measure(5, "km")))
    b = a.validated_copy(distance=measure(6, "km"))
    assert differing_fields(leaf_digests(a), leaf_digests(b)) == ("distance.original_value", "distance.value")


def test_default_policy_keeps_all_and_merge_requires_opt_in():
    reg = ConflictRegistry()
    c = reg.record(
        ctx(), ConflictKind.CROSS_SOURCE_DISAGREEMENT, ("r2", "r1"), ("file.gpx", "synthetic"), ("distance",)
    )
    assert reg.resolve(ctx(), c.conflict_id, {"r1": "synthetic", "r2": "file.gpx"}).status is ConflictStatus.UNRESOLVED
    strict = ConflictRegistry(ConflictPolicy(mode=ResolutionMode.PREFER_SOURCE_PRIORITY, source_priority=("file.gpx",)))
    c2 = strict.record(ctx(), ConflictKind.CROSS_SOURCE_DISAGREEMENT, ("r1", "r2"), ("synthetic", "file.gpx"), ("x",))
    with pytest.raises(PolicyDeniedError):
        strict.resolve(ctx(), c2.conflict_id, {"r1": "synthetic", "r2": "file.gpx"})


def test_deterministic_priority_resolution_preserves_originals():
    pol = ConflictPolicy(
        mode=ResolutionMode.PREFER_SOURCE_PRIORITY,
        source_priority=("file.fit", "synthetic"),
        mergeable_sources=frozenset({"file.fit", "synthetic"}),
    )
    for _ in range(3):
        reg = ConflictRegistry(pol)
        c = reg.record(ctx(), ConflictKind.CROSS_SOURCE_DISAGREEMENT, ("b", "a"), ("synthetic", "file.fit"), ("d",))
        r = reg.resolve(ctx(), c.conflict_id, {"a": "synthetic", "b": "file.fit"})
        assert r.preferred_record_id == "b" and r.record_ids == ("a", "b") and r.resolution_reason.endswith("file.fit")


def test_conflicts_scoped_per_subject():
    reg = ConflictRegistry()
    c = reg.record(ctx(), ConflictKind.CROSS_SOURCE_DISAGREEMENT, ("a", "b"), ("s1", "s2"), ("d",))
    assert reg.list(ctx(tenant="tenant-b")) == []
    with pytest.raises(NotFoundError):
        reg.resolve(ctx(tenant="tenant-b"), c.conflict_id, {})
