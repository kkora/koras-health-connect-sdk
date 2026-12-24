from datetime import timedelta

import pytest
from tests.support.factories import ctx
from tests.support.records import T0, envelope

from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.core.clock import FixedClock
from koras_health_connect.core.errors import PolicyDeniedError
from koras_health_connect.models.activity import ActivityRecord
from koras_health_connect.models.values import measure
from koras_health_connect.privacy.retention import RetentionEvaluator, RetentionObligation
from koras_health_connect.privacy.source_policy import PolicyRegistry

pytestmark = pytest.mark.feature("HC-SDK-077")


def setup(days=None, hr_days=None):
    reg = PolicyRegistry()
    limits = {}
    if days is not None:
        limits[DataCategory.ACTIVITY] = days
    if hr_days is not None:
        limits[DataCategory.HEART_RATE] = hr_days
    if limits:
        reg.restrict("synthetic", retention_max_age_days=limits)
    clock = FixedClock(T0)
    return RetentionEvaluator(reg, clock), clock


def test_expired_records_denied_with_fake_clock():
    ev, clock = setup(days=7)
    rec = ActivityRecord(**envelope())
    d = ev.check_readable(ctx(), rec)
    assert d.obligation is RetentionObligation.DELETE_AFTER and d.expires_at == T0 + timedelta(days=7)
    clock.advance(days=7)
    with pytest.raises(PolicyDeniedError):
        ev.check_readable(ctx(), rec)
    assert [x.record_id for x in ev.due_for_deletion([rec])] == [rec.record_id]
    assert ev.filter_readable(ctx(), [rec]) == []


def test_shorter_provider_specific_category_limit_governs():
    ev, clock = setup(days=30, hr_days=3)
    rec = ActivityRecord(**envelope(avg_heart_rate=measure(140, "bpm")))
    d = ev.evaluate(rec)
    assert d.governing_category is DataCategory.HEART_RATE and d.max_age_days == 3
    plain = ActivityRecord(**envelope("p"))
    assert ev.evaluate(plain).max_age_days == 30


def test_missing_policy_treated_as_expired_and_no_limit_is_explicit():
    ev, _ = setup()
    unknown = ActivityRecord(**envelope(source="unregistered_src"))
    assert ev.evaluate(unknown).obligation is RetentionObligation.UNKNOWN_POLICY and ev.evaluate(unknown).expired
    assert ev.evaluate(ActivityRecord(**envelope())).obligation is RetentionObligation.NONE


def test_cross_scope_check_rejected():
    from koras_health_connect.core.errors import ScopeViolationError

    ev, _ = setup(days=1)
    with pytest.raises(ScopeViolationError):
        ev.check_readable(ctx(tenant="tenant-b"), ActivityRecord(**envelope()))
