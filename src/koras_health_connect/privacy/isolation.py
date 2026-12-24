"""User and tenant isolation (HC-SDK-071).

Every operation is bound to an explicit consumer-owned ``RequestContext``. There is no global
mutable user state: stores are keyed by scope and refuse cross-scope access.
"""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Iterator
from typing import Any

from koras_health_connect.abstractions.contracts import RecordScope, RequestContext
from koras_health_connect.core.errors import AuthorizationError, ScopeViolationError

#: Namespace for deterministic, scoped record identifiers (TD-02).
_RECORD_NAMESPACE = uuid.UUID("6f6b1d1e-58c4-4b1a-9a63-0c1f9c0f5a11")


def require_context(ctx: object) -> RequestContext:
    """Return ``ctx`` if it is a valid ``RequestContext``; otherwise raise HC-AUTH-001."""
    if not isinstance(ctx, RequestContext):
        raise AuthorizationError("A RequestContext is required for this operation.")
    return ctx


def assert_same_scope(ctx: RequestContext, scope: RecordScope) -> None:
    """Raise HC-AUTH-002 if ``scope`` does not belong to the context's tenant/subject."""
    if (ctx.tenant_id, ctx.subject_id) != (scope.tenant_id, scope.subject_id):
        raise ScopeViolationError()


def scoped_record_id(
    scope: RecordScope, source_namespace: str, source_record_id: str, source_version: str | None = None
) -> str:
    """Deterministic record ID scoped to tenant and subject.

    The same source record imported twice in the same scope yields the same ID (idempotent
    replay); the same source record ID in a different tenant or subject never collides.
    """
    # JSON encoding makes the name injective: no choice of parts can collide with another.
    name = json.dumps([scope.tenant_id, scope.subject_id, source_namespace, source_record_id, source_version or ""])
    return str(uuid.uuid5(_RECORD_NAMESPACE, name))


class ScopedStore[T]:
    """Thread-safe in-memory map partitioned by (tenant, subject).

    Reference implementation for tests and samples; consumers provide durable storage.
    There is deliberately no method that lists across scopes.
    """

    def __init__(self) -> None:
        self._data: dict[tuple[str, str], dict[str, T]] = {}
        self._lock = threading.RLock()

    @staticmethod
    def _key(ctx: RequestContext) -> tuple[str, str]:
        require_context(ctx)
        return (ctx.tenant_id, ctx.subject_id)

    def put(self, ctx: RequestContext, key: str, value: T) -> None:
        with self._lock:
            self._data.setdefault(self._key(ctx), {})[key] = value

    def get(self, ctx: RequestContext, key: str) -> T | None:
        with self._lock:
            return self._data.get(self._key(ctx), {}).get(key)

    def items(self, ctx: RequestContext) -> Iterator[tuple[str, T]]:
        with self._lock:
            snapshot = list(self._data.get(self._key(ctx), {}).items())
        return iter(snapshot)

    def delete(self, ctx: RequestContext, key: str) -> bool:
        with self._lock:
            return self._data.get(self._key(ctx), {}).pop(key, None) is not None

    def delete_scope(self, ctx: RequestContext) -> int:
        with self._lock:
            return len(self._data.pop(self._key(ctx), {}))

    def count(self, ctx: RequestContext) -> int:
        with self._lock:
            return len(self._data.get(self._key(ctx), {}))

    def __repr__(self) -> str:  # never reveal scope identifiers
        return f"ScopedStore(scopes={len(self._data)})"


def bind_record_scope(ctx: RequestContext, record: Any) -> None:
    """Verify that a record carrying a ``scope`` attribute belongs to ``ctx``."""
    scope = getattr(record, "scope", None)
    if not isinstance(scope, RecordScope):
        raise AuthorizationError("Record has no scope binding.")
    assert_same_scope(ctx, scope)
