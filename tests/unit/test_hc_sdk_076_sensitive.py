import json

import pytest

from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.core.redaction import contains_sensitive_pattern
from koras_health_connect.models.activity import ActivityRecord
from koras_health_connect.models.base import ProviderMetric
from koras_health_connect.models.values import MeasuredValue, ValueStatus, measure
from koras_health_connect.models.workout import Sample, TrackPoint, WorkoutRecord
from koras_health_connect.privacy.classification import Sensitivity
from koras_health_connect.privacy.sensitive import project, safe_summary, strip_route, withhold
from tests.support.records import envelope, instant

pytestmark = pytest.mark.feature("HC-SDK-076")


def workout():
    a = ActivityRecord(**envelope("a"))
    return WorkoutRecord(
        **envelope("w"),
        activity_id=a.record_id,
        route=(TrackPoint(latitude=47.123456, longitude=8.654321),),
        samples=(Sample(time=instant(), heart_rate=150.0, power=200.0),),
        extensions=(ProviderMetric(namespace="synthetic.effort_label", text_value="hard"),),
    )


def test_route_excluded_by_default_and_identity_never_projected():
    out = project(workout(), allowed_categories={DataCategory.WORKOUT, DataCategory.HEART_RATE})
    blob = json.dumps(out)
    assert "47.123456" not in blob and "route" not in out
    assert "scope" not in out and "tenant-a" not in blob
    assert out["samples"][0]["heart_rate"] == 150.0


def test_route_included_only_with_location_permission():
    out = project(
        workout(),
        permitted={Sensitivity.HEALTH, Sensitivity.LOCATION, Sensitivity.OPERATIONAL},
        allowed_categories={DataCategory.WORKOUT, DataCategory.LOCATION},
    )
    assert out["route"][0]["latitude"] == 47.123456


def test_category_specific_fields_withheld():
    out = project(workout(), allowed_categories={DataCategory.WORKOUT})
    assert "heart_rate" not in out["samples"][0] and out["samples"][0]["power"] == 200.0


def test_extensions_and_include_paths():
    assert "extensions" not in project(workout())
    a = ActivityRecord(**envelope(distance=measure(5, "km"), avg_heart_rate=measure(140, "bpm")))
    out = project(a, include_paths=["distance"])
    assert set(out) == {"distance"}


def test_strip_route_and_withhold_marker():
    w = strip_route(workout())
    assert w.route == () and safe_summary(w)["route_points"] == 0
    assert withhold(measure(1, "bpm")).status is ValueStatus.WITHHELD
    assert withhold(MeasuredValue.missing()).status is ValueStatus.MISSING


def test_safe_summary_has_no_values():
    s = safe_summary(workout())
    assert s == {
        "record_type": "workout",
        "quality": "unchecked",
        "laps": 0,
        "samples": 1,
        "route_points": 1,
        "extensions": 1,
    }
    assert not contains_sensitive_pattern(json.dumps(s))
