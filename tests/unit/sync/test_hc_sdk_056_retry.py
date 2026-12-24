import random

import pytest

from koras_health_connect.core.cancellation import CancellationToken
from koras_health_connect.core.config import RetrySettings
from koras_health_connect.core.errors import (
    AuthorizationError,
    ContractValidationError,
    OperationCancelledError,
    PolicyDeniedError,
    RateLimitedError,
    SourceUnavailableError,
    TransientError,
    TransportError,
)
from koras_health_connect.synchronization.retry import RetryPolicy
from tests.unit.sync.helpers import ACT, engine

pytestmark = pytest.mark.feature("HC-SDK-056")


class Flaky:
    def __init__(self, errors):
        self.errors = list(errors)
        self.calls = 0

    def __call__(self):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return "ok"


def policy(**kw):
    slept = []
    p = RetryPolicy(RetrySettings(**kw), sleeper=lambda s, c: slept.append(s) or False, rng=random.Random(1))
    return p, slept


@pytest.mark.parametrize("err", [TransientError(), RateLimitedError(), SourceUnavailableError(), TransportError()])
def test_transient_failures_retry_within_budget(err):
    p, slept = policy(max_attempts=3)
    out = p.call(Flaky([err, err]))
    assert out.value == "ok" and out.retries == 2 and len(slept) == 2


@pytest.mark.parametrize("err", [AuthorizationError(), PolicyDeniedError(), ContractValidationError()])
def test_permanent_and_denied_failures_never_retried(err):
    p, slept = policy()
    f = Flaky([err])
    with pytest.raises(type(err)):
        p.call(f)
    assert f.calls == 1 and slept == []


def test_capped_attempts_and_backoff_bounds():
    p, slept = policy(max_attempts=4, base_delay_seconds=1, max_delay_seconds=3)
    f = Flaky([TransientError()] * 10)
    with pytest.raises(TransientError):
        p.call(f)
    assert f.calls == 4 and len(slept) == 3 and all(0 <= s <= 3 for s in slept)
    nj = RetryPolicy(RetrySettings(jitter=False, base_delay_seconds=1, max_delay_seconds=10))
    assert [nj.delay(n, TransientError()) for n in (1, 2, 3, 5)] == [1, 2, 4, 10]


def test_retry_after_honoured_and_never_shortened():
    p, slept = policy(max_retry_after_seconds=60)
    p.call(Flaky([RateLimitedError(retry_after=12)]))
    assert slept == [12]
    p2, slept2 = policy(max_retry_after_seconds=60)
    with pytest.raises(RateLimitedError):  # waiting less than asked would violate Retry-After: stop instead
        p2.call(Flaky([RateLimitedError(retry_after=999)]))
    assert slept2 == []


def test_deterministic_with_seeded_rng_and_cancellation_during_wait():
    a = RetryPolicy(rng=random.Random(7))
    b = RetryPolicy(rng=random.Random(7))
    assert [a.delay(i, TransientError()) for i in range(1, 5)] == [b.delay(i, TransientError()) for i in range(1, 5)]
    token = CancellationToken()
    p = RetryPolicy(sleeper=lambda s, c: (token.cancel("user"), True)[1])
    with pytest.raises(OperationCancelledError):
        p.call(Flaky([TransientError()]), token)


def test_engine_recovers_from_synthetic_429_and_5xx():
    from koras_health_connect.providers.synthetic import FaultPlan

    eng, sink, store, *_ = engine(
        faults=FaultPlan(rate_limited_on_pages=frozenset({1}), unavailable_on_pages=frozenset({2}))
    )
    from tests.support.factories import ctx

    r = eng.run(ctx(), ACT)
    assert r.status.value == "completed" and r.retries == 2
