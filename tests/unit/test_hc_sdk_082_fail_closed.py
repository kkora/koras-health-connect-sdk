from datetime import timedelta

import pytest

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Operation, Purpose
from koras_health_connect.core.errors import PolicyDeniedError
from koras_health_connect.privacy.engine import DenyReason, denial_code
from koras_health_connect.privacy.source_policy import PolicyRegistry
from tests.support.factories import ctx, grant, make_engine

pytestmark = pytest.mark.feature("HC-SDK-082")


def test_allow_is_scoped_sealed_and_verifiable():
    engine, *_ = make_engine(grant())
    c = ctx()
    d = engine.require(c, Operation.STORE, [DataCategory.ACTIVITY])
    assert d.allowed and d.seal and d.consent_grant_ids == ("g1",) and d.policy_version
    assert engine.verify(d, c, operation=Operation.STORE)
    assert not engine.verify(d, c, operation=Operation.EXPORT)
    assert not engine.verify(d, ctx(tenant="tenant-b"))
    forged = d.model_copy(update={"categories": frozenset({DataCategory.LOCATION})})
    assert not engine.verify(forged, c)
    other_engine, *_ = make_engine(grant())
    assert not other_engine.verify(d, c)


def test_decisions_expire():
    engine, _, clock = make_engine(grant(), decision_ttl=timedelta(seconds=30))
    c = ctx()
    d = engine.decide(c, Operation.STORE, [DataCategory.ACTIVITY])
    clock.advance(31)
    assert not engine.verify(d, c)


@pytest.mark.parametrize(
    ("kwargs", "op", "cats", "reason"),
    [
        ({}, Operation.STORE, [], DenyReason.NO_CATEGORIES),
        (
            {"purpose": Purpose.DISPLAY, "destination": Destination.USER_DISPLAY},
            Operation.STORE,
            [DataCategory.ACTIVITY],
            DenyReason.OPERATION_PURPOSE_MISMATCH,
        ),
        ({}, Operation.AI_DISCLOSE, [DataCategory.ACTIVITY], DenyReason.OPERATION_PURPOSE_MISMATCH),
        ({"source": "garmin"}, Operation.READ, [DataCategory.ACTIVITY], DenyReason.SOURCE_DISABLED),
    ],
)
def test_negative_policy_matrix(kwargs, op, cats, reason):
    engine, *_ = make_engine(grant(), grant(source="garmin", gid="g2"))
    d = engine.decide(ctx(**kwargs), op, cats)
    assert not d.allowed and reason in d.reasons and d.seal is None


def test_missing_consent_and_scope_mismatch_deny():
    engine, *_ = make_engine()
    d = engine.decide(ctx(), Operation.STORE, [DataCategory.ACTIVITY])
    assert not d.allowed and denial_code(d) == "HC-POL-003"
    engine2, *_ = make_engine(grant(tenant="tenant-b"))
    assert not engine2.decide(ctx(), Operation.STORE, [DataCategory.ACTIVITY]).allowed


def test_invalid_context_and_policy_outage_fail_closed():
    engine, *_ = make_engine(grant())
    d = engine.decide(None, Operation.READ, [DataCategory.ACTIVITY])  # type: ignore[arg-type]
    assert not d.allowed and DenyReason.INVALID_CONTEXT in d.reasons and denial_code(d) == "HC-AUTH-001"

    class BrokenRegistry(PolicyRegistry):
        def get(self, source_id):
            raise RuntimeError("policy backend down")

    broken, *_ = make_engine(grant(), registry=BrokenRegistry())
    d = broken.decide(ctx(), Operation.READ, [DataCategory.ACTIVITY])
    assert not d.allowed and d.reasons == (DenyReason.POLICY_ERROR,)
    with pytest.raises(PolicyDeniedError) as ei:
        broken.require(ctx(), Operation.READ, [DataCategory.ACTIVITY])
    assert ei.value.code == "HC-POL-004" and "policy backend down" not in str(ei.value.to_dict())


def test_held_source_typed_error_code():
    engine, *_ = make_engine(grant(source="oura"))
    with pytest.raises(PolicyDeniedError) as ei:
        engine.require(ctx(source="oura"), Operation.READ, [DataCategory.SLEEP])
    assert ei.value.code == "HC-POL-002"


def test_live_access_requires_engine_and_policy_opt_in():
    engine, *_ = make_engine(grant())
    d = engine.decide(ctx(), Operation.READ, [DataCategory.ACTIVITY], live_access=True)
    assert DenyReason.LIVE_ACCESS_DISABLED in d.reasons


def test_test_only_sources_refused_when_disabled():
    engine, *_ = make_engine(grant(), allow_test_only_sources=False)
    assert DenyReason.TEST_ONLY_SOURCE in engine.decide(ctx(), Operation.STORE, [DataCategory.ACTIVITY]).reasons


def test_recheck_detects_revocation():
    engine, store, clock = make_engine(grant())
    c = ctx()
    d = engine.decide(c, Operation.STORE, [DataCategory.ACTIVITY])
    assert engine.recheck(d, c)
    store.revoke("tenant-a", "subject-1", "g1", clock.now())
    assert engine.verify(d, c) and not engine.recheck(d, c)


def test_decisions_cannot_be_forged_through_public_engine_api():
    """Regression (independent review #1): no public path produces a valid seal for a hand-made decision."""
    import hashlib
    import hmac
    import uuid
    from datetime import timedelta

    from tests.support.factories import T0

    engine, *_ = make_engine()  # no consent at all
    c = ctx()
    assert not engine.decide(c, Operation.READ, [DataCategory.WORKOUT]).allowed
    assert not hasattr(engine, "sign") and not hasattr(engine, "verify_signature")
    from koras_health_connect.privacy.engine import AccessDecision, context_fingerprint

    forged = AccessDecision(
        decision_id=uuid.uuid4().hex,
        allowed=True,
        operation=Operation.READ,
        source_id="synthetic",
        categories=frozenset({DataCategory.WORKOUT}),
        context_fingerprint=context_fingerprint(c),
        issued_at=T0,
        expires_at=T0 + timedelta(days=365),
    )
    payload = forged.canonical_bytes()
    with pytest.raises(PolicyDeniedError):
        engine.bind_read(forged, c, payload, live_access=False)  # binding refuses unverified decisions
    guess = forged.model_copy(update={"seal": hmac.new(b"x" * 32, payload, hashlib.sha256).hexdigest()})
    assert not engine.verify(guess, c)
    short = forged.model_copy(update={"expires_at": T0 + timedelta(minutes=1)})
    assert not engine.verify(short, c)


def test_overlong_decision_lifetime_rejected_even_with_valid_seal():
    from datetime import timedelta

    engine, *_ = make_engine(grant(), decision_ttl=timedelta(minutes=5))
    d = engine.decide(ctx(), Operation.STORE, [DataCategory.ACTIVITY])
    stretched = d.model_copy(update={"expires_at": d.issued_at + timedelta(days=1)})
    assert engine.verify(d, ctx()) and not engine.verify(stretched, ctx())


def test_scope_and_live_conditions_are_sealed_and_rechecked():
    engine, *_ = make_engine(grant(scopes=["activity.read"]))
    c = ctx()
    d = engine.decide(c, Operation.STORE, [DataCategory.ACTIVITY], required_scope="activity.read")
    assert d.allowed and engine.verify(d, c, required_scope="activity.read")
    assert not engine.verify(d, c, required_scope="sleep.read")
    plain = engine.decide(c, Operation.STORE, [DataCategory.ACTIVITY], required_scope="activity.read")
    assert not engine.verify(plain, c, live_access=True) and not engine.verify(plain, c, upstream=True)
    assert engine.recheck(d, c)


def test_operation_destination_redistribution_and_upstream_rules():
    engine, *_ = make_engine(grant())
    store_to_ai = engine.decide(ctx(destination=Destination.AI_ASSISTANT), Operation.STORE, [DataCategory.ACTIVITY])
    assert DenyReason.OPERATION_DESTINATION_MISMATCH in store_to_ai.reasons
    third = engine.decide(
        ctx(purpose=Purpose.EXPORT, destination=Destination.THIRD_PARTY), Operation.EXPORT, [DataCategory.ACTIVITY]
    )
    assert DenyReason.REDISTRIBUTION_NOT_ALLOWED in third.reasons
    up = engine.decide(ctx(purpose=Purpose.DELETION), Operation.DELETE, [DataCategory.ACTIVITY], upstream=True)
    assert DenyReason.UPSTREAM_NOT_ALLOWED in up.reasons


def test_export_gate_applies_by_purpose_and_destination():
    reg = PolicyRegistry()
    reg.restrict("synthetic", export_allowed=False)
    engine, *_ = make_engine(grant(), registry=reg)
    d = engine.decide(
        ctx(purpose=Purpose.EXPORT, destination=Destination.USER_EXPORT), Operation.READ, [DataCategory.ACTIVITY]
    )
    assert DenyReason.EXPORT_NOT_ALLOWED in d.reasons


def test_decision_never_outlives_consent_or_policy():
    from tests.support.factories import T0

    engine, *_ = make_engine(grant(expires=T0 + timedelta(seconds=10)), decision_ttl=timedelta(hours=1))
    d = engine.decide(ctx(), Operation.STORE, [DataCategory.ACTIVITY])
    assert d.expires_at == T0 + timedelta(seconds=10)
    reg = PolicyRegistry()
    reg.restrict("synthetic", expires_at=T0 + timedelta(seconds=5))
    engine2, *_ = make_engine(grant(), registry=reg, decision_ttl=timedelta(hours=1))
    assert engine2.decide(ctx(), Operation.STORE, [DataCategory.ACTIVITY]).expires_at == T0 + timedelta(seconds=5)
