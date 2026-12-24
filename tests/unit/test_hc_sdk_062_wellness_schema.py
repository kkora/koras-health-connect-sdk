import pytest
from pydantic import ValidationError
from tests.support.records import envelope, interval

from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.models.base import ScoreScale, classifier_for
from koras_health_connect.models.values import ValueStatus, measure
from koras_health_connect.models.wellness import Aggregation, ObservationKind, WellnessMetric, WellnessObservation
from koras_health_connect.privacy.classification import field_paths

pytestmark = pytest.mark.feature("HC-SDK-062")


def test_sample_vs_aggregate_distinguished():
    s = WellnessObservation(
        **envelope(interval=interval(0, None)),
        metric=WellnessMetric.HEART_RATE,
        kind=ObservationKind.SAMPLE,
        aggregation=Aggregation.POINT,
        value=measure(60, "bpm"),
    )
    a = WellnessObservation(
        **envelope("r2"),
        metric=WellnessMetric.STEPS,
        kind=ObservationKind.AGGREGATE,
        aggregation=Aggregation.SUM,
        value=measure(1000, "count"),
    )
    assert s.kind is ObservationKind.SAMPLE and a.kind is ObservationKind.AGGREGATE
    with pytest.raises(ValidationError):
        WellnessObservation(
            **envelope(interval=interval(0, None)),
            metric=WellnessMetric.STEPS,
            kind=ObservationKind.AGGREGATE,
            value=measure(1, "count"),
        )
    with pytest.raises(ValidationError):
        WellnessObservation(
            **envelope(),
            metric=WellnessMetric.HEART_RATE,
            kind=ObservationKind.SAMPLE,
            aggregation=Aggregation.SUM,
            value=measure(1, "bpm"),
        )


def test_unknown_value_is_missing_not_zero():
    o = WellnessObservation(**envelope(), metric=WellnessMetric.STRESS, kind=ObservationKind.AGGREGATE)
    assert o.value.status is ValueStatus.MISSING and o.value.value is None


def test_unknown_metric_requires_source_name_and_round_trips():
    with pytest.raises(ValidationError):
        WellnessObservation(**envelope(), metric=WellnessMetric.OTHER, kind=ObservationKind.AGGREGATE)
    o = WellnessObservation(
        **envelope(),
        metric=WellnessMetric.OTHER,
        source_metric_name="vendor_index",
        kind=ObservationKind.AGGREGATE,
        value=measure(3, "score"),
        scale=ScoreScale(minimum=0, maximum=5, label="vendor"),
        context={"window": "daily"},
    )
    assert WellnessObservation.model_validate(o.to_json_dict()) == o


def test_context_bounds_and_scale_order():
    with pytest.raises(ValidationError):
        WellnessObservation(
            **envelope(), metric=WellnessMetric.STEPS, kind=ObservationKind.AGGREGATE, context={"Bad Key": "x"}
        )
    with pytest.raises(ValidationError):
        ScoreScale(minimum=10, maximum=1)


def test_data_category_mapping():
    def obs(m):
        return WellnessObservation(**envelope(), metric=m, kind=ObservationKind.AGGREGATE)

    assert obs(WellnessMetric.HRV).data_category is DataCategory.HEART_RATE
    assert obs(WellnessMetric.HYDRATION).data_category is DataCategory.NUTRITION
    assert obs(WellnessMetric.STEPS).data_category is DataCategory.WELLNESS


def test_every_field_explicitly_classified():
    c = classifier_for(WellnessObservation)
    assert [p for p in field_paths(WellnessObservation) if c.explain("wellness", p)[1] is None] == []
