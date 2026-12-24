"""Explicit data conflict representation and resolution (HC-SDK-058).

Conflicts are first-class records, not overwrites:
- ``SAME_IDENTITY_DIFFERENT_CONTENT``: the same source record and version arrives with different
  content. The incoming version is not persisted over the stored one.
- ``CROSS_SOURCE_DISAGREEMENT``: duplicate candidates from different sources report different values.

Resolution is deterministic and policy-driven. The default policy keeps everything visible and
unresolved. Preferring a source is allowed only when the consumer enables it *and* lists the
sources as mergeable (respecting terms that restrict combining provider data). Resolution never
deletes originals; it designates a preferred record and keeps the rest with lineage.
"""

from __future__ import annotations

import hashlib
import threading
from enum import StrEnum

from koras_health_connect.abstractions.contracts import ContractModel, RequestContext
from koras_health_connect.core.errors import NotFoundError, PolicyDeniedError
from koras_health_connect.privacy.isolation import assert_same_scope


class ConflictKind(StrEnum):
    SAME_IDENTITY_DIFFERENT_CONTENT = "same_identity_different_content"
    CROSS_SOURCE_DISAGREEMENT = "cross_source_disagreement"


class ConflictStatus(StrEnum):
    UNRESOLVED = "unresolved"
    RESOLVED = "resolved"


class Conflict(ContractModel):
    conflict_id: str
    kind: ConflictKind
    tenant_id: str
    subject_id: str
    record_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    differing_fields: tuple[str, ...]
    status: ConflictStatus = ConflictStatus.UNRESOLVED
    preferred_record_id: str | None = None
    resolution_reason: str | None = None


class ResolutionMode(StrEnum):
    KEEP_ALL = "keep_all"
    PREFER_SOURCE_PRIORITY = "prefer_source_priority"


class ConflictPolicy(ContractModel):
    mode: ResolutionMode = ResolutionMode.KEEP_ALL
    source_priority: tuple[str, ...] = ()
    mergeable_sources: frozenset[str] = frozenset()


def differing_fields(existing: dict[str, str], incoming: dict[str, str]) -> tuple[str, ...]:
    """Value-free list of paths whose digests differ (or exist on one side only)."""
    paths = set(existing) | set(incoming)
    return tuple(sorted(p for p in paths if existing.get(p) != incoming.get(p)))[:64]


class ConflictRegistry:
    def __init__(self, policy: ConflictPolicy | None = None) -> None:
        self.policy = policy or ConflictPolicy()
        self._conflicts: dict[str, Conflict] = {}
        self._incoming: dict[str, object] = {}  # conflict ID -> incoming record retained for resolution
        self._lock = threading.Lock()

    def record(
        self,
        ctx: RequestContext,
        kind: ConflictKind,
        record_ids: tuple[str, ...],
        source_ids: tuple[str, ...],
        fields: tuple[str, ...],
        *,
        incoming: object | None = None,
    ) -> Conflict:
        ordered = tuple(sorted(set(record_ids)))
        incoming_digest = ""
        if incoming is not None:
            from koras_health_connect.synchronization.dedup import record_digest

            incoming_digest = record_digest(incoming)  # type: ignore[arg-type]
        # The incoming content is part of the identity: new content after a resolution opens a new conflict,
        # and an accepted record can never be swapped for different content under the same conflict ID.
        cid = hashlib.sha256(
            "|".join((ctx.tenant_id, ctx.subject_id, kind, *ordered, *fields, incoming_digest)).encode()
        ).hexdigest()[:24]
        conflict = Conflict(
            conflict_id=cid,
            kind=kind,
            tenant_id=ctx.tenant_id,
            subject_id=ctx.subject_id,
            record_ids=ordered,
            source_ids=tuple(sorted(set(source_ids))),
            differing_fields=fields,
        )
        with self._lock:
            if incoming is not None and cid not in self._conflicts:
                self._incoming[cid] = incoming
            return self._conflicts.setdefault(cid, conflict)

    def incoming(self, ctx: RequestContext, conflict_id: str) -> object | None:
        """The retained incoming record for a conflict, for the conflict's own tenant/subject only."""
        with self._lock:
            c = self._conflicts.get(conflict_id)
            if c is None or (c.tenant_id, c.subject_id) != (ctx.tenant_id, ctx.subject_id):
                return None
            return self._incoming.get(conflict_id)

    def mark_resolved(
        self, ctx: RequestContext, conflict_id: str, *, preferred_record_id: str, reason: str
    ) -> Conflict:
        with self._lock:
            c = self._conflicts.get(conflict_id)
            if c is None or (c.tenant_id, c.subject_id) != (ctx.tenant_id, ctx.subject_id):
                raise NotFoundError()
            resolved = c.validated_copy(
                status=ConflictStatus.RESOLVED, preferred_record_id=preferred_record_id, resolution_reason=reason[:64]
            )
            self._conflicts[conflict_id] = resolved
            self._incoming.pop(conflict_id, None)
            return resolved

    def purge(self, tenant_id: str, subject_id: str, source_id: str | None = None) -> int:
        with self._lock:
            ids = [
                cid
                for cid, c in self._conflicts.items()
                if (c.tenant_id, c.subject_id) == (tenant_id, subject_id)
                and (source_id is None or source_id in c.source_ids)
            ]
            for cid in ids:
                del self._conflicts[cid]
                self._incoming.pop(cid, None)
            return len(ids)

    def list(self, ctx: RequestContext, *, unresolved_only: bool = False) -> list[Conflict]:
        with self._lock:
            items = [
                c for c in self._conflicts.values() if (c.tenant_id, c.subject_id) == (ctx.tenant_id, ctx.subject_id)
            ]
        if unresolved_only:
            items = [c for c in items if c.status is ConflictStatus.UNRESOLVED]
        return sorted(items, key=lambda c: c.conflict_id)

    def resolve(self, ctx: RequestContext, conflict_id: str, record_sources: dict[str, str]) -> Conflict:
        """Apply the configured policy deterministically. ``record_sources`` maps record ID → source ID."""
        with self._lock:
            conflict = self._conflicts.get(conflict_id)
        if conflict is None or (conflict.tenant_id, conflict.subject_id) != (ctx.tenant_id, ctx.subject_id):
            raise NotFoundError()
        p = self.policy
        if p.mode is ResolutionMode.KEEP_ALL:
            return conflict
        if not set(conflict.source_ids) <= p.mergeable_sources:
            raise PolicyDeniedError(
                "Resolution across these sources is not enabled.", details={"reason": "sources_not_mergeable"}
            )
        ranked = sorted(
            conflict.record_ids,
            key=lambda rid: (
                p.source_priority.index(record_sources[rid])
                if record_sources.get(rid) in p.source_priority
                else len(p.source_priority),
                rid,
            ),
        )
        resolved = conflict.validated_copy(
            status=ConflictStatus.RESOLVED,
            preferred_record_id=ranked[0],
            resolution_reason=f"{p.mode.value}:{record_sources.get(ranked[0], 'unknown')}",
        )
        with self._lock:
            self._conflicts[conflict_id] = resolved
        return resolved


def check_scope(ctx: RequestContext, conflict: Conflict) -> None:
    from koras_health_connect.abstractions.contracts import RecordScope

    assert_same_scope(ctx, RecordScope(tenant_id=conflict.tenant_id, subject_id=conflict.subject_id))
