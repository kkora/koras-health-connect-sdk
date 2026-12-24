"""Consent revocation enforcement (HC-SDK-079).

Revocation (a) marks the grant revoked in the consumer consent store, so every subsequent policy
decision denies; (b) cancels in-flight work registered for the same tenant/subject/source, so
running syncs stop and never commit a checkpoint; and (c) opens tracked downstream cleanup tasks
(stored-data deletion, credential removal) whose completion requires consumer evidence.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum

from koras_health_connect.abstractions.contracts import ContractModel
from koras_health_connect.core.cancellation import CancellationToken
from koras_health_connect.core.clock import Clock, SystemClock
from koras_health_connect.core.errors import NotFoundError
from koras_health_connect.privacy.consent import ConsentStore


class CleanupKind(StrEnum):
    DELETE_STORED_DATA = "delete_stored_data"
    REMOVE_CREDENTIALS = "remove_credentials"
    PURGE_CACHES = "purge_caches"


class CleanupStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class CleanupTask(ContractModel):
    task_id: str
    kind: CleanupKind
    tenant_id: str
    subject_id: str
    source_id: str
    status: CleanupStatus = CleanupStatus.PENDING
    evidence_ref: str | None = None
    updated_at: datetime


class RevocationResult(ContractModel):
    grant_id: str
    revoked_at: datetime
    already_revoked: bool
    cancelled_operations: int
    cleanup_tasks: tuple[CleanupTask, ...]


_Key = tuple[str, str, str]


class RevocationCoordinator:
    def __init__(
        self,
        consent_store: ConsentStore,
        clock: Clock | None = None,
        *,
        cleanup_kinds: tuple[CleanupKind, ...] = (CleanupKind.DELETE_STORED_DATA, CleanupKind.REMOVE_CREDENTIALS),
    ) -> None:
        self._store = consent_store
        self._clock = clock or SystemClock()
        self._kinds = cleanup_kinds
        self._tokens: dict[_Key, set[CancellationToken]] = {}
        self._tasks: dict[str, CleanupTask] = {}
        self._tasks_by_grant: dict[tuple[str, str, str, int], list[str]] = {}
        self._revoked_at: dict[_Key, datetime] = {}
        self.listener_failures = 0
        self._listeners: list[Callable[[str, str, str], None]] = []
        self._lock = threading.RLock()

    def register_operation(
        self, tenant_id: str, subject_id: str, source_id: str, *, decision_issued_at: datetime | None = None
    ) -> CancellationToken:
        """Register in-flight work; revocation for the same scope cancels the returned token.

        Pass the issue time of the decision that authorized the work: if the scope was revoked at
        or after that time (a revocation racing the registration), the token is returned already
        cancelled. Checkpoint commits additionally re-check consent (``PolicyEngine.recheck``).
        """
        token = CancellationToken()
        key = (tenant_id, subject_id, source_id)
        with self._lock:
            revoked = self._revoked_at.get(key)
            if revoked is not None and decision_issued_at is not None and revoked >= decision_issued_at:
                token.cancel("consent_revoked")
                return token
            self._tokens.setdefault(key, set()).add(token)
        return token

    def release_operation(self, tenant_id: str, subject_id: str, source_id: str, token: CancellationToken) -> None:
        with self._lock:
            self._tokens.get((tenant_id, subject_id, source_id), set()).discard(token)

    def on_revoke(self, listener: Callable[[str, str, str], None]) -> None:
        """Register a callback (tenant, subject, source) e.g. to drop cached credentials."""
        self._listeners.append(listener)

    def revoke(self, tenant_id: str, subject_id: str, grant_id: str) -> RevocationResult:
        now = self._clock.now()
        grant = None
        for g in self._grants(tenant_id, subject_id):
            if g.grant_id == grant_id:
                grant = g
                break
        if grant is None:
            raise NotFoundError()
        already = grant.revoked_at is not None
        updated = self._store.revoke(tenant_id, subject_id, grant_id, now)
        if updated is None:
            raise NotFoundError()
        source = grant.source_id
        key = (tenant_id, subject_id, source)
        with self._lock:
            # Monotonic marker taken *after* the store applied the revocation, so a decision issued
            # concurrently with the revoke is still treated as stale at registration.
            marker = max(self._clock.now(), updated.revoked_at or now)
            self._revoked_at[key] = max(self._revoked_at.get(key, marker), marker)
            tokens = list(self._tokens.pop(key, set()))
            # Tasks are created once per grant *before* any listener runs, so a failing listener can
            # never leave a revocation without tracked cleanup; a retry fills in missing kinds.
            # Keyed by grant *version*: a re-granted (higher version) grant that is revoked again
            # gets its own cleanup, while retries of the same revocation stay idempotent.
            gkey = (tenant_id, subject_id, grant_id, updated.version)
            existing_kinds = {self._tasks[t].kind for t in self._tasks_by_grant.get(gkey, [])}
            tasks: list[CleanupTask] = []
            for kind in self._kinds:
                if kind in existing_kinds:
                    continue
                task = CleanupTask(
                    task_id=uuid.uuid4().hex,
                    kind=kind,
                    tenant_id=tenant_id,
                    subject_id=subject_id,
                    source_id=source,
                    updated_at=now,
                )
                self._tasks[task.task_id] = task
                self._tasks_by_grant.setdefault(gkey, []).append(task.task_id)
                tasks.append(task)
        for t in tokens:
            t.cancel("consent_revoked")
        for listener in list(self._listeners):
            try:
                listener(tenant_id, subject_id, source)
            except Exception:  # noqa: BLE001 - one failing listener must not stop revocation
                self.listener_failures += 1
        return RevocationResult(
            grant_id=grant_id,
            revoked_at=updated.revoked_at or now,
            already_revoked=already,
            cancelled_operations=len(tokens),
            cleanup_tasks=tuple(tasks),
        )

    def _grants(self, tenant_id: str, subject_id: str):  # type: ignore[no-untyped-def]
        all_for = getattr(self._store, "all_for", None)
        if callable(all_for):
            return all_for(tenant_id, subject_id)
        raise NotFoundError("Consent store cannot enumerate grants for revocation.")

    def complete_cleanup(self, task_id: str, *, evidence_ref: str) -> CleanupTask:
        if not evidence_ref:
            raise ValueError("cleanup completion requires consumer evidence")
        return self._update(task_id, CleanupStatus.COMPLETED, evidence_ref)

    def fail_cleanup(self, task_id: str) -> CleanupTask:
        return self._update(task_id, CleanupStatus.FAILED, None)

    def _update(self, task_id: str, status: CleanupStatus, evidence: str | None) -> CleanupTask:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise NotFoundError()
            task = task.validated_copy(status=status, evidence_ref=evidence, updated_at=self._clock.now())
            self._tasks[task_id] = task
            return task

    def outstanding(self, tenant_id: str, subject_id: str) -> list[CleanupTask]:
        with self._lock:
            return [
                t
                for t in self._tasks.values()
                if (t.tenant_id, t.subject_id) == (tenant_id, subject_id) and t.status is not CleanupStatus.COMPLETED
            ]
