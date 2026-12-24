"""Cooperative cancellation tokens used by sync, import and revocation (HC-SDK-079, HC-SDK-083)."""

from __future__ import annotations

import threading

from koras_health_connect.core.errors import OperationCancelledError


class CancellationToken:
    """Thread-safe, one-way cancellation flag. Reasons are short, value-free codes."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._reason: str | None = None
        self._lock = threading.Lock()

    def cancel(self, reason: str = "cancelled") -> None:
        with self._lock:
            if not self._event.is_set():
                self._reason = reason[:64]
                self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    @property
    def reason(self) -> str | None:
        return self._reason

    def raise_if_cancelled(self) -> None:
        if self._event.is_set():
            raise OperationCancelledError(details={"reason": self._reason or "cancelled"})

    def wait(self, timeout: float) -> bool:
        return self._event.wait(timeout)


NEVER_CANCELLED = CancellationToken()
