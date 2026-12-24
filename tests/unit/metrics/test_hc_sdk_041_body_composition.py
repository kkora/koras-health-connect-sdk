import pytest

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Operation, Purpose
from koras_health_connect.models import BodyMeasurement, BodyMetric, measure
from koras_health_connect.models.base import classifier_for
from koras_health_connect.normalization.metrics import comparable
from koras_health_connect.privacy.classification import Sensitivity
from tests.support.factories import ctx, grant, make_engine
from tests.support.records import envelope
from tests.unit.metrics.w3_helpers import codes

pytestmark = pytest.mark.feature("HC-SDK-041")


def body(metric, value, unit, method=None, rid="b"):
    return BodyMeasurement(**envelope(rid), metric=metric, value=measure(value, unit), method=method)


def test_kg_lb_and_composition_types_distinct():
    w = body(BodyMetric.WEIGHT, 170, "lb", "scale")
    assert round(w.value.value, 2) == 77.11 and w.value.original_unit == "lb"
    fat, lean = body(BodyMetric.BODY_FAT_PERCENT, 18, "%", "bia", "f"), body(BodyMetric.LEAN_MASS, 60, "kg", "bia", "l")
    assert fat.metric != lean.metric and not comparable(fat, lean)


def test_non_comparable_methods_and_unknown_method():
    bia, dexa = (
        body(BodyMetric.BODY_FAT_PERCENT, 18, "%", "bia"),
        body(BodyMetric.BODY_FAT_PERCENT, 21, "%", "dexa", "d"),
    )
    assert not comparable(bia, dexa) and comparable(bia, body(BodyMetric.BODY_FAT_PERCENT, 19, "%", "BIA", "b2"))
    assert not comparable(
        body(BodyMetric.BODY_FAT_PERCENT, 18, "%"), body(BodyMetric.BODY_FAT_PERCENT, 18, "%", rid="x")
    )
    assert "METHOD_UNKNOWN" in codes(body(BodyMetric.BODY_FAT_PERCENT, 18, "%"))


def test_protected_classification_applies():
    assert classifier_for(BodyMeasurement).classify("body", "value.value") is Sensitivity.HEALTH
    engine, *_ = make_engine(grant(categories=[DataCategory.ACTIVITY]))
    assert not engine.decide(
        ctx(purpose=Purpose.DISPLAY, destination=Destination.USER_DISPLAY), Operation.DISPLAY, [DataCategory.BODY]
    ).allowed
