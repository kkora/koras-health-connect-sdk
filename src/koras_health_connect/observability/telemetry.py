"""SDK observability (HC-SDK-093).

Optional structured telemetry hooks. Disabled by default (``NullTelemetrySink``). Events carry an
allowlisted name, an outcome, an error code, a duration and a small set of allowlisted
low-cardinality attributes. Identifiers (tenant, subject, connection, account), tokens, routes
and health values are never accepted: unknown attribute keys raise, string values are restricted
to short enum-like tokens and numeric attributes are limited to counters.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from typing import Protocol, runtime_checkable

from koras_health_connect.abstractions.contracts import ContractModel, OperationOutcome
from koras_health_connect.core.clock import Clock, SystemClock
from koras_health_connect.core.errors import ERROR_CODES, HealthConnectError

EVENT_NAMES = frozenset(
    {
        "sdk.initialized",
        "adapter.registered",
        "adapter.read_page",
        "import.file",
        "sync.run",
        "sync.page",
        "sync.checkpoint_commit",
        "sync.retry",
        "policy.decision",
        "ai.disclosure_decision",
        "export.run",
        "deletion.request",
        "consent.revoked",
        "connection.state_change",
        "oauth.flow",
        "token.refresh",
        "webhook.received",
    }
)

#: Allowed attribute keys → kind ("token" short enum-like string, "count" non-negative int).
ATTRIBUTES: Mapping[str, str] = {
    "source_kind": "token",  # synthetic | file | provider | native
    "format": "token",
    "operation": "token",
    "record_type": "token",
    "decision": "token",
    "state": "token",
    "attempt": "count",
    "records": "count",
    "pages": "count",
    "duplicates": "count",
    "rejected": "count",
    "bytes_bucket": "token",
}
_TOKEN = re.compile(r"^[a-z][a-z0-9_.-]{0,31}$")


class TelemetryEvent(ContractModel):
    name: str
    outcome: OperationOutcome
    timestamp: datetime
    duration_ms: float | None = None
    error_code: str | None = None
    attributes: dict[str, str | int] = {}


@runtime_checkable
class TelemetrySink(Protocol):
    def emit(self, event: TelemetryEvent) -> None: ...


class NullTelemetrySink:
    def emit(self, event: TelemetryEvent) -> None:
        return None


class InMemoryTelemetrySink:
    def __init__(self, capacity: int = 10_000) -> None:
        self.events: list[TelemetryEvent] = []
        self._capacity = capacity
        self._lock = threading.Lock()

    def emit(self, event: TelemetryEvent) -> None:
        with self._lock:
            if len(self.events) < self._capacity:
                self.events.append(event)


def bytes_bucket(n: int) -> str:
    for limit, label in ((1 << 10, "lt_1k"), (1 << 20, "lt_1m"), (16 << 20, "lt_16m")):
        if n < limit:
            return label
    return "ge_16m"


class Telemetry:
    """Validating front end for a sink. Sink failures never affect SDK operations."""

    def __init__(self, sink: TelemetrySink | None = None, *, enabled: bool = False, clock: Clock | None = None) -> None:
        self._sink: TelemetrySink = sink if (enabled and sink is not None) else NullTelemetrySink()
        self.enabled = enabled and sink is not None
        self._clock = clock or SystemClock()
        self.dropped = 0

    @staticmethod
    def _validate(name: str, error_code: str | None, attributes: Mapping[str, object]) -> dict[str, str | int]:
        if name not in EVENT_NAMES:
            raise ValueError(f"telemetry event name not allowlisted: {name!r}")
        if error_code is not None and error_code not in ERROR_CODES:
            raise ValueError("unknown error code")
        clean: dict[str, str | int] = {}
        for key, value in attributes.items():
            kind = ATTRIBUTES.get(key)
            if kind is None:
                raise ValueError(f"telemetry attribute not allowlisted: {key!r}")
            if kind == "count":
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise ValueError(f"attribute {key!r} must be a non-negative int")
                clean[key] = value
            else:
                if not isinstance(value, str) or not _TOKEN.match(value):
                    raise ValueError(f"attribute {key!r} must be a short lower-case token")
                clean[key] = value
        return clean

    def emit(
        self,
        name: str,
        outcome: OperationOutcome,
        *,
        duration_ms: float | None = None,
        error_code: str | None = None,
        **attributes: object,
    ) -> None:
        self._emit(name, outcome, duration_ms, error_code, attributes)

    def _emit(
        self,
        name: str,
        outcome: OperationOutcome,
        duration_ms: float | None,
        error_code: str | None,
        attributes: Mapping[str, object],
    ) -> None:
        clean = self._validate(name, error_code, attributes)  # validation always runs (catches misuse in tests)
        if not self.enabled:
            return
        event = TelemetryEvent(
            name=name,
            outcome=outcome,
            timestamp=self._clock.now(),
            duration_ms=duration_ms,
            error_code=error_code,
            attributes=clean,
        )
        try:
            self._sink.emit(event)
        except Exception:  # noqa: BLE001 - telemetry must never break the operation
            self.dropped += 1

    @contextmanager
    def span(self, name: str, **attributes: object) -> Iterator[dict[str, object]]:
        """Time a block; emits success/failure with the typed error code if an SDK error escapes."""
        extra: dict[str, object] = {}
        start = time.perf_counter()
        try:
            yield extra
        except HealthConnectError as err:
            outcome = (
                OperationOutcome.CANCELLED
                if err.code == "HC-CAN-001"
                else (
                    OperationOutcome.DENIED
                    if err.category.value in ("policy", "authorization")
                    else OperationOutcome.FAILED
                )
            )
            self._emit(name, outcome, (time.perf_counter() - start) * 1000, err.code, {**attributes, **extra})
            raise
        except BaseException:
            self._emit(
                name,
                OperationOutcome.FAILED,
                (time.perf_counter() - start) * 1000,
                "HC-SYS-001",
                {**attributes, **extra},
            )
            raise
        self._emit(name, OperationOutcome.SUCCESS, (time.perf_counter() - start) * 1000, None, {**attributes, **extra})
