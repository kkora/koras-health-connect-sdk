from datetime import timedelta

import pytest
from pydantic import ValidationError
from tests.support.factories import T0, VERIFIER, ctx, grant

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose
from koras_health_connect.core.clock import FixedClock
from koras_health_connect.privacy.consent import (
    ConsentEvaluator,
    ConsentReason,
    HmacGrantVerifier,
    InMemoryConsentStore,
)

pytestmark = pytest.mark.feature("HC-SDK-022")


def evaluator(*grants, clock=None):
    store = InMemoryConsentStore()
    for g in grants:
        store.put(g)
    return ConsentEvaluator(store, VERIFIER, clock or FixedClock(T0)), store


def test_allowed_when_grant_matches():
    ev, _ = evaluator(grant())
    d = ev.evaluate(ctx(), DataCategory.ACTIVITY)
    assert d.allowed and d.reason is ConsentReason.GRANTED and d.grant_id == "g1"


@pytest.mark.parametrize(
    ("g", "c", "reason"),
    [
        (None, ctx(), ConsentReason.NO_GRANT),
        (grant(sign=False), ctx(), ConsentReason.UNTRUSTED),
        (grant(issuer="someone-else"), ctx(), ConsentReason.UNTRUSTED),
        (grant(expires=T0), ctx(), ConsentReason.EXPIRED),
        (grant(issued=T0 + timedelta(hours=1), expires=T0 + timedelta(days=2)), ctx(), ConsentReason.NOT_YET_VALID),
        (grant(tenant="tenant-b"), ctx(), ConsentReason.NO_GRANT),
        (grant(subject="subject-2"), ctx(), ConsentReason.NO_GRANT),
        (grant(categories=[DataCategory.SLEEP]), ctx(), ConsentReason.CATEGORY_MISMATCH),
        (grant(purposes=[Purpose.DISPLAY]), ctx(), ConsentReason.PURPOSE_MISMATCH),
        (grant(destinations=[Destination.USER_DISPLAY]), ctx(), ConsentReason.DESTINATION_MISMATCH),
        (grant(connection="c1"), ctx(connection="c2"), ConsentReason.CONNECTION_MISMATCH),
    ],
)
def test_denied_matrix(g, c, reason):
    ev, _ = evaluator(*([g] if g else []))
    d = ev.evaluate(c, DataCategory.ACTIVITY)
    assert not d.allowed and d.reason is reason


def test_tampered_grant_fails_verification():
    g = grant().model_copy(update={"categories": frozenset(DataCategory)})
    ev, _ = evaluator(g.model_copy(update={"purposes": frozenset({Purpose.SYNC, Purpose.AI_DISCLOSURE})}))
    assert ev.evaluate(ctx(), DataCategory.ACTIVITY).reason is ConsentReason.UNTRUSTED


def test_revocation_and_scope_requirement():
    ev, store = evaluator(grant(scopes=["activity.read"]))
    assert ev.evaluate(ctx(), DataCategory.ACTIVITY, required_scope="activity.read").allowed
    assert ev.evaluate(ctx(), DataCategory.ACTIVITY, required_scope="sleep.read").reason is ConsentReason.SCOPE_MISMATCH
    store.revoke("tenant-a", "subject-1", "g1", T0)
    assert ev.evaluate(ctx(), DataCategory.ACTIVITY).reason is ConsentReason.REVOKED


def test_expiry_with_clock_advance():
    clock = FixedClock(T0)
    ev, _ = evaluator(grant(expires=T0 + timedelta(minutes=5)), clock=clock)
    assert ev.evaluate(ctx(), DataCategory.ACTIVITY).allowed
    clock.advance(minutes=5)
    assert ev.evaluate(ctx(), DataCategory.ACTIVITY).reason is ConsentReason.EXPIRED


def test_verifier_exception_denies():
    class Boom:
        def verify(self, g):
            raise RuntimeError("boom")

    store = InMemoryConsentStore()
    store.put(grant())
    assert (
        ConsentEvaluator(store, Boom(), FixedClock(T0)).evaluate(ctx(), DataCategory.ACTIVITY).reason
        is ConsentReason.UNTRUSTED
    )


def test_grant_validation_and_versioning():
    with pytest.raises(ValidationError):
        grant(categories=[])
    with pytest.raises(ValidationError):
        grant(expires=T0 - timedelta(days=2))
    store = InMemoryConsentStore()
    store.put(grant())
    with pytest.raises(ValueError):
        store.put(grant())
    store.put(grant(version=2))
    with pytest.raises(ValueError):
        HmacGrantVerifier(b"short", ["x"])
    assert "k" * 32 not in repr(VERIFIER)


class _MultiVersionStore:
    def __init__(self, grants):
        self._g = grants

    def grants_for(self, t, s, src):
        return list(self._g)


def test_superseded_versions_never_honoured():
    v1 = grant(version=1)
    v2_narrow = grant(version=2, categories=[DataCategory.SLEEP])
    ev = ConsentEvaluator(_MultiVersionStore([v1, v2_narrow]), VERIFIER, FixedClock(T0))
    assert ev.evaluate(ctx(), DataCategory.ACTIVITY).reason is ConsentReason.CATEGORY_MISMATCH
    v2_expired = grant(version=2, expires=T0)
    ev = ConsentEvaluator(_MultiVersionStore([v1, v2_expired]), VERIFIER, FixedClock(T0))
    assert not ev.evaluate(ctx(), DataCategory.ACTIVITY).allowed


def test_revocation_on_any_version_revokes_grant():
    v1_revoked = grant(version=1).model_copy(update={"revoked_at": T0})
    v2 = grant(version=2)
    ev = ConsentEvaluator(_MultiVersionStore([v1_revoked, v2]), VERIFIER, FixedClock(T0))
    assert ev.evaluate(ctx(), DataCategory.ACTIVITY).reason is ConsentReason.REVOKED
