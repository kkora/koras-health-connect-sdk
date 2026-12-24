"""Bounded retry for transient synchronization failures (HC-SDK-056).

Retries only errors whose ``retryable`` flag is set (transient, rate limit, temporarily
unavailable, transport). Authorization, policy, validation and integrity failures are never
retried. Backoff is exponential with full jitter, capped, and ``Retry-After`` is honoured up to a
configured maximum. Sleeping is cancellable. Clock, sleeper and RNG are injectable so behaviour
is deterministic in tests.
"""

from __future__ import annotations

import random
from collections.abc import Callable

from koras_health_connect.core.cancellation import NEVER_CANCELLED, CancellationToken
from koras_health_connect.core.config import RetrySettings
from koras_health_connect.core.errors import HealthConnectError, OperationCancelledError

Sleeper = Callable[[float, CancellationToken], bool]
"""Waits ``seconds``; returns True if cancelled while waiting."""


def cancellable_sleep(seconds: float, cancel: CancellationToken) -> bool:
    return cancel.wait(seconds)


class RetryOutcome[T]:
    __slots__ = ("attempts", "delays", "value")

    def __init__(self, value: T, attempts: int, delays: list[float]) -> None:
        self.value = value
        self.attempts = attempts
        self.delays = delays

    @property
    def retries(self) -> int:
        return self.attempts - 1


class RetryPolicy:
    def __init__(
        self,
        settings: RetrySettings | None = None,
        *,
        sleeper: Sleeper = cancellable_sleep,
        rng: random.Random | None = None,
    ) -> None:
        self.settings = settings or RetrySettings()
        self._sleep = sleeper
        self._rng = rng or random.Random()  # noqa: S311 - jitter, not security

    def delay(self, attempt: int, error: HealthConnectError) -> float:
        s = self.settings
        if error.retry_after is not None:
            return max(0.0, float(error.retry_after))
        ceiling = min(s.max_delay_seconds, s.base_delay_seconds * (2 ** (attempt - 1)))
        return self._rng.uniform(0, ceiling) if s.jitter else ceiling

    def call[T](self, fn: Callable[[], T], cancel: CancellationToken = NEVER_CANCELLED) -> RetryOutcome[T]:
        delays: list[float] = []
        attempt = 0
        while True:
            attempt += 1
            cancel.raise_if_cancelled()
            try:
                return RetryOutcome(fn(), attempt, delays)
            except HealthConnectError as err:
                if not err.retryable or attempt >= self.settings.max_attempts:
                    raise
                wait = self.delay(attempt, err)
                if err.retry_after is not None and wait > self.settings.max_retry_after_seconds:
                    raise  # honour Retry-After: never retry earlier than the source asked; give up instead
                delays.append(wait)
                if self._sleep(wait, cancel):
                    raise OperationCancelledError(details={"reason": cancel.reason or "cancelled"}) from err
