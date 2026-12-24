"""Exact deduplication and conservative cross-source candidates (HC-SDK-057).

- Exact: a record whose (source namespace, source record ID, version) was already committed in
  the same scope with identical content is an idempotent replay and is skipped.
- Same identity, different content: reported to the conflict detector (HC-SDK-058), never
  silently overwritten.
- Cross-source: activities from *different* sources in the same scope that overlap in time,
  duration and distance become ``DuplicateCandidate`` entries. Nothing is merged or deleted.
- Comparisons never cross tenant or subject boundaries.
"""

from __future__ import annotations

import threading
from typing import Any

from koras_health_connect.abstractions.contracts import ContractModel, RequestContext
from koras_health_connect.models import ActivityRecord, CanonicalRecord, SportType
from koras_health_connect.models.provenance import content_digest
from koras_health_connect.privacy.isolation import assert_same_scope

START_WINDOW_S = 120.0
DURATION_TOLERANCE = 0.05
DISTANCE_TOLERANCE = 0.03
_FAMILY = {SportType.RUNNING: "foot", SportType.WALKING: "foot", SportType.HIKING: "foot"}


def record_digest(record: CanonicalRecord) -> str:
    """Content digest excluding ingestion-specific provenance and quality (stable across replays)."""
    data = record.to_json_dict()
    prov = data.pop("provenance", {})
    data.pop("quality", None)
    data["_identity"] = [prov.get("source_namespace"), prov.get("source_record_id"), prov.get("source_record_version")]
    return content_digest(data)


def leaf_digests(record: CanonicalRecord) -> dict[str, str]:
    """Per-field digests (path → hash) for value-free difference reporting."""
    out: dict[str, str] = {}

    def walk(v: Any, path: str) -> None:
        if isinstance(v, dict):
            for k, sub in v.items():
                if k in ("provenance", "quality"):
                    continue
                walk(sub, f"{path}.{k}" if path else k)
        else:
            out[path] = content_digest({"v": v})

    walk(record.to_json_dict(), "")
    return out


class DuplicateCandidate(ContractModel):
    record_id: str
    candidate_record_id: str
    candidate_source_id: str
    score: float
    reasons: tuple[str, ...]


class _Entry(ContractModel):
    record_id: str
    source_id: str
    digest: str
    fields: dict[str, str]
    sport: str | None = None
    start: float | None = None
    duration: float | None = None
    distance: float | None = None


class DedupIndex:
    """Scoped in-memory index (reference). Consumers may back it with their own storage."""

    def __init__(self) -> None:
        self._by_identity: dict[tuple[str, str, tuple[str, str, str]], _Entry] = {}
        self._activities: dict[tuple[str, str], list[_Entry]] = {}
        self._lock = threading.RLock()

    @staticmethod
    def identity(record: CanonicalRecord) -> tuple[str, str, str]:
        p = record.provenance
        return (p.source_namespace, p.source_record_id, p.source_record_version or "")

    def _key(self, record: CanonicalRecord) -> tuple[str, str, tuple[str, str, str]]:
        return (record.scope.tenant_id, record.scope.subject_id, self.identity(record))

    def lookup(self, ctx: RequestContext, record: CanonicalRecord) -> tuple[str, dict[str, str]] | None:
        """(digest, field digests) previously committed for this identity in this scope, if any."""
        assert_same_scope(ctx, record.scope)
        with self._lock:
            e = self._by_identity.get(self._key(record))
        return (e.digest, e.fields) if e else None

    def is_exact_duplicate(self, ctx: RequestContext, record: CanonicalRecord) -> bool:
        found = self.lookup(ctx, record)
        return found is not None and found[0] == record_digest(record)

    def candidates(self, ctx: RequestContext, record: CanonicalRecord) -> list[DuplicateCandidate]:
        assert_same_scope(ctx, record.scope)
        if not isinstance(record, ActivityRecord):
            return []
        me = self._entry(record)
        out: list[DuplicateCandidate] = []
        with self._lock:
            pool = list(self._activities.get((record.scope.tenant_id, record.scope.subject_id), []))
        for other in pool:
            # Same-source pairs are compared for offline files (the same activity exported twice has a new
            # file fingerprint); provider sources have stable record IDs, handled by exact dedup.
            same_source = other.source_id == me.source_id and not me.source_id.startswith("file.")
            if same_source or other.record_id == me.record_id:
                continue
            reasons, score = self._compare(me, other)
            if reasons is not None:
                out.append(
                    DuplicateCandidate(
                        record_id=me.record_id,
                        candidate_record_id=other.record_id,
                        candidate_source_id=other.source_id,
                        score=score,
                        reasons=reasons,
                    )
                )
        return sorted(out, key=lambda c: (-c.score, c.candidate_record_id))

    @staticmethod
    def _compare(a: _Entry, b: _Entry) -> tuple[tuple[str, ...] | None, float]:
        if a.start is None or b.start is None or abs(a.start - b.start) > START_WINDOW_S:
            return None, 0.0
        fam_a = _FAMILY.get(SportType(a.sport), a.sport) if a.sport else None
        fam_b = _FAMILY.get(SportType(b.sport), b.sport) if b.sport else None
        if fam_a and fam_b and "unknown" not in (fam_a, fam_b) and fam_a != fam_b:
            return None, 0.0
        reasons = ["start_within_window"]
        score = 0.4
        if a.duration and b.duration:
            if abs(a.duration - b.duration) / max(a.duration, b.duration) > DURATION_TOLERANCE:
                return None, 0.0
            reasons.append("duration_match")
            score += 0.3
        if a.distance and b.distance:
            if abs(a.distance - b.distance) / max(a.distance, b.distance) > DISTANCE_TOLERANCE:
                return None, 0.0
            reasons.append("distance_match")
            score += 0.3
        return tuple(reasons), round(score, 2)

    @staticmethod
    def _entry(record: CanonicalRecord) -> _Entry:
        e = _Entry(
            record_id=record.record_id,
            source_id=record.provenance.source_id,
            digest=record_digest(record),
            fields=leaf_digests(record),
        )
        if isinstance(record, ActivityRecord):
            dur = record.elapsed_time.value or record.interval.duration_seconds
            e = e.model_copy(
                update={
                    "sport": record.sport.value,
                    "start": record.interval.start.utc.timestamp(),
                    "duration": dur,
                    "distance": record.distance.value,
                }
            )
        return e

    def purge(self, tenant_id: str, subject_id: str, source_id: str | None = None) -> int:
        """Forget a scope's entries (optionally one source), e.g. after revocation or deletion."""
        with self._lock:
            keys = [
                k
                for k, e in self._by_identity.items()
                if (k[0], k[1]) == (tenant_id, subject_id) and (source_id is None or e.source_id == source_id)
            ]
            for k in keys:
                del self._by_identity[k]
            bucket = self._activities.get((tenant_id, subject_id), [])
            bucket[:] = [e for e in bucket if source_id is not None and e.source_id != source_id]
            return len(keys)

    def commit(self, ctx: RequestContext, records: list[CanonicalRecord]) -> None:
        """Record successfully persisted records (call only after a valid durable ack)."""
        with self._lock:
            for r in records:
                assert_same_scope(ctx, r.scope)
                entry = self._entry(r)
                self._by_identity[self._key(r)] = entry
                if isinstance(r, ActivityRecord):
                    bucket = self._activities.setdefault((r.scope.tenant_id, r.scope.subject_id), [])
                    bucket[:] = [x for x in bucket if x.record_id != r.record_id] + [entry]
