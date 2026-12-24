from datetime import timedelta

import pytest
from pydantic import ValidationError

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Operation, Purpose
from koras_health_connect.core.errors import ConfigurationError, PolicyDeniedError
from koras_health_connect.privacy.engine import DenyReason
from koras_health_connect.privacy.source_policy import (
    HELD_SOURCES,
    PROVIDER_SOURCES,
    PolicyRegistry,
    SourcePolicy,
    SourceStatus,
    builtin_policies,
    narrow,
)
from tests.support.factories import T0, ctx, grant, make_engine

pytestmark = pytest.mark.feature("HC-SDK-074")


def test_every_catalogued_provider_denied_by_default():
    reg = PolicyRegistry()
    for source, status in PROVIDER_SOURCES.items():
        p = reg.get(source)
        assert p is not None and p.status is status and not p.usable and not p.allowed_categories
    assert {reg.get(s).status for s in HELD_SOURCES} == {SourceStatus.POLICY_HOLD}


def test_unreviewed_source_denies_even_with_consent():
    engine, *_ = make_engine(grant(source="garmin"), grant(source="unknown_src", gid="g2"))
    for source, reason in [
        ("garmin", DenyReason.SOURCE_DISABLED),
        ("unknown_src", DenyReason.UNKNOWN_SOURCE),
        ("strava", DenyReason.SOURCE_POLICY_HOLD),
    ]:
        d = engine.decide(ctx(source=source), Operation.READ, [DataCategory.ACTIVITY])
        assert not d.allowed and reason in d.reasons


def test_consent_alone_insufficient_when_policy_narrower():
    reg = PolicyRegistry()
    reg.restrict("synthetic", allowed_categories={DataCategory.ACTIVITY})
    engine, *_ = make_engine(grant(), registry=reg)
    assert engine.decide(ctx(), Operation.READ, [DataCategory.ACTIVITY]).allowed
    d = engine.decide(ctx(), Operation.READ, [DataCategory.SLEEP])
    assert not d.allowed and DenyReason.CATEGORY_NOT_ALLOWED in d.reasons


def test_consumer_cannot_widen_or_reactivate_held_sources():
    reg = PolicyRegistry()
    reg.restrict("file.gpx", export_allowed=False)
    with pytest.raises(ConfigurationError):
        reg.restrict("file.gpx", export_allowed=True)
    with pytest.raises(ConfigurationError):
        reg.restrict("file.gpx", allowed_purposes={Purpose.AI_DISCLOSURE})
    with pytest.raises(ConfigurationError):
        reg.restrict("file.gpx", bogus=True)
    with pytest.raises(PolicyDeniedError):
        reg.register(SourcePolicy(source_id="strava", policy_version="x", status=SourceStatus.POLICY_HOLD))
    with pytest.raises(ValidationError):
        SourcePolicy(source_id="oura", policy_version="x", status=SourceStatus.APPROVED, approval_evidence_ref="e")


def test_activation_path_requires_evidence():
    reg = PolicyRegistry()
    approved = SourcePolicy(
        source_id="polar",
        policy_version="2027.1",
        status=SourceStatus.APPROVED,
        approval_evidence_ref="owner-approval-ref",
        allowed_categories={DataCategory.ACTIVITY},
        allowed_purposes={Purpose.SYNC},
        allowed_destinations={Destination.CONSUMER_STORAGE},
    )
    with pytest.raises(ConfigurationError):
        reg.register(approved.model_copy(update={"approval_evidence_ref": None, "status": SourceStatus.CANDIDATE}))
    assert reg.register(approved).status is SourceStatus.APPROVED
    with pytest.raises(ConfigurationError):
        reg.register(approved)  # approved policies can only be narrowed afterwards
    with pytest.raises(ValidationError):
        SourcePolicy(source_id="polar", policy_version="x", status=SourceStatus.APPROVED)


def test_stale_policy_denies():
    reg = PolicyRegistry()
    reg.restrict("synthetic", expires_at=T0 + timedelta(minutes=1))
    engine, _, clock = make_engine(grant(), registry=reg)
    assert engine.decide(ctx(), Operation.READ, [DataCategory.ACTIVITY]).allowed
    clock.advance(minutes=2)
    assert DenyReason.POLICY_NOT_CURRENT in engine.decide(ctx(), Operation.READ, [DataCategory.ACTIVITY]).reasons
    with pytest.raises(ConfigurationError):
        reg.restrict("synthetic", expires_at=None)


@pytest.mark.parametrize(
    ("purpose", "destination", "allowed"),
    [
        (Purpose.SYNC, Destination.CONSUMER_STORAGE, True),
        (Purpose.DISPLAY, Destination.USER_DISPLAY, True),
        (Purpose.AI_DISCLOSURE, Destination.AI_ASSISTANT, False),
        (Purpose.SYNC, Destination.THIRD_PARTY, False),
    ],
)
def test_file_source_purpose_destination_matrix(purpose, destination, allowed):
    engine, *_ = make_engine(grant(source="file.gpx"))
    op = {
        Purpose.SYNC: Operation.STORE,
        Purpose.DISPLAY: Operation.DISPLAY,
        Purpose.AI_DISCLOSURE: Operation.AI_DISCLOSE,
    }[purpose]
    d = engine.decide(ctx(source="file.gpx", purpose=purpose, destination=destination), op, [DataCategory.ACTIVITY])
    assert d.allowed is allowed


def test_narrow_location_removes_location_everywhere_and_retention_takes_minimum():
    base = next(p for p in builtin_policies() if p.source_id == "synthetic")
    n = narrow(base, location_allowed=False, retention_max_age_days={DataCategory.SLEEP: 30})
    assert DataCategory.LOCATION not in n.allowed_categories and not n.ai_location_allowed
    n2 = narrow(n, retention_max_age_days={DataCategory.SLEEP: 90})
    assert n2.retention_max_age_days[DataCategory.SLEEP] == 30
    assert n2.policy_version.startswith("sdk-")


def test_policy_validation_invariants():
    with pytest.raises(ValidationError):
        SourcePolicy(
            source_id="x_src",
            policy_version="1",
            status=SourceStatus.CANDIDATE,
            ai_disclosure_categories={DataCategory.SLEEP},
        )
    with pytest.raises(ValidationError):
        SourcePolicy(
            source_id="x_src",
            policy_version="1",
            status=SourceStatus.CANDIDATE,
            allowed_categories={DataCategory.LOCATION},
        )
    with pytest.raises(ConfigurationError):
        PolicyRegistry([builtin_policies()[0], builtin_policies()[0]])
