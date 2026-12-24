import math

import pytest
from pydantic import ValidationError

from koras_health_connect.models.activity import ActivityRecord
from koras_health_connect.models.base import classifier_for
from koras_health_connect.models.values import measure
from koras_health_connect.models.workout import Lap, Sample, StrengthSet, SwimLength, TrackPoint, WorkoutRecord
from koras_health_connect.privacy.classification import Sensitivity, field_paths
from tests.support.records import envelope, instant, interval

pytestmark = pytest.mark.feature("HC-SDK-064")


def activity():
    return ActivityRecord(**envelope("a"))


def test_nested_laps_samples_route():
    w = WorkoutRecord(
        **envelope("w"),
        activity_id=activity().record_id,
        laps=(
            Lap(index=0, interval=interval(0, 600), distance=measure(1, "mi")),
            Lap(index=1, interval=interval(600, 1200)),
        ),
        samples=(Sample(time=instant(0), heart_rate=120.0), Sample(time=instant(1))),
        route=(TrackPoint(latitude=10.5, longitude=20.25),),
    )
    assert w.laps[0].distance.original_unit == "mi" and w.laps[1].distance.value is None
    assert w.samples[1].heart_rate is None
    assert WorkoutRecord.model_validate(w.to_json_dict()) == w


def test_missing_sensors_and_gps_allowed():
    w = WorkoutRecord(**envelope("w"), activity_id=activity().record_id)
    assert w.route == () and w.samples == ()


@pytest.mark.parametrize(
    "bad",
    [
        {"laps": (Lap(index=1, interval=interval()), Lap(index=0, interval=interval()))},
        {"laps": (Lap(index=0, interval=interval()), Lap(index=0, interval=interval()))},
    ],
)
def test_invalid_hierarchy_rejected(bad):
    with pytest.raises(ValidationError):
        WorkoutRecord(**envelope("w"), activity_id=activity().record_id, **bad)


def test_invalid_references_and_values_rejected():
    w_env = envelope("w")
    with pytest.raises(ValidationError):
        WorkoutRecord(**w_env, activity_id=w_env["record_id"])
    with pytest.raises(ValidationError):
        TrackPoint(latitude=91, longitude=0)
    with pytest.raises(ValidationError):
        Sample(time=instant(), power=math.nan)
    with pytest.raises(ValidationError):
        StrengthSet(index=0, repetitions=-1)
    assert SwimLength(index=0, interval=interval(0, 30), length=measure(25, "yd")).length.original_unit == "yd"


def test_route_classified_as_location_and_all_fields_classified():
    c = classifier_for(WorkoutRecord)
    paths = field_paths(WorkoutRecord)
    assert [p for p in paths if c.explain("workout", p)[1] is None] == []
    assert all(c.classify("workout", p) is Sensitivity.LOCATION for p in paths if p.startswith("route"))


def test_required_categories_reflect_contained_data():
    from koras_health_connect.abstractions.contracts import DataCategory
    from koras_health_connect.models.base import ProviderMetric

    aid = activity().record_id
    plain = WorkoutRecord(**envelope("w"), activity_id=aid)
    assert plain.required_categories == {DataCategory.WORKOUT}
    rich = WorkoutRecord(
        **envelope("w2"),
        activity_id=aid,
        route=(TrackPoint(latitude=1, longitude=1),),
        samples=(Sample(time=instant(), heart_rate=100.0),),
        extensions=(ProviderMetric(namespace="vendor.extra", text_value="y"),),
    )
    assert rich.required_categories == {
        DataCategory.WORKOUT,
        DataCategory.LOCATION,
        DataCategory.HEART_RATE,
        DataCategory.PROVIDER_EXTENSION,
    }
    hr_activity = ActivityRecord(**envelope("a2", avg_heart_rate=measure(120, "bpm")))
    assert DataCategory.HEART_RATE in hr_activity.required_categories


def test_invalid_values_still_require_category_consent():
    from koras_health_connect.abstractions.contracts import DataCategory
    from koras_health_connect.models.values import MeasuredValue

    a = ActivityRecord(**envelope("a3", max_heart_rate=MeasuredValue.invalid(185, "bpm")))
    assert DataCategory.HEART_RATE in a.required_categories
    w = WorkoutRecord(
        **envelope("w3"),
        activity_id=a.record_id,
        laps=(Lap(index=0, interval=interval(), energy=MeasuredValue.invalid(10, "kcal")),),
    )
    assert DataCategory.ENERGY in w.required_categories
