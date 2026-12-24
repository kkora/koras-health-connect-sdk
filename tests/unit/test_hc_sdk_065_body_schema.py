import pytest
from pydantic import ValidationError
from tests.support.records import envelope

from koras_health_connect.models.base import classifier_for
from koras_health_connect.models.body import BodyMeasurement, BodyMetric
from koras_health_connect.models.values import ValueStatus, measure
from koras_health_connect.privacy.classification import field_paths

pytestmark = pytest.mark.feature("HC-SDK-065")


def test_mass_and_composition():
    w = BodyMeasurement(**envelope(), metric=BodyMetric.WEIGHT, value=measure(154, "lb"), method="scale")
    assert w.value.unit == "kg" and w.value.original_unit == "lb"
    f = BodyMeasurement(**envelope("f"), metric=BodyMetric.BODY_FAT_PERCENT, value=measure(18.5, "%"), method="bia")
    assert BodyMeasurement.model_validate(f.to_json_dict()) == f


@pytest.mark.parametrize(
    ("metric", "unit"), [(BodyMetric.WEIGHT, "m"), (BodyMetric.BODY_FAT_PERCENT, "kg"), (BodyMetric.HEIGHT, "lb")]
)
def test_invalid_units_rejected(metric, unit):
    with pytest.raises(ValidationError):
        BodyMeasurement(**envelope(), metric=metric, value=measure(1, unit))


def test_absent_method_and_value_explicit():
    b = BodyMeasurement(**envelope(), metric=BodyMetric.LEAN_MASS)
    assert b.method is None and b.value.status is ValueStatus.MISSING
    with pytest.raises(ValidationError):
        BodyMeasurement(**envelope(), metric=BodyMetric.OTHER)
    with pytest.raises(ValidationError):
        BodyMeasurement(**envelope(), metric=BodyMetric.WEIGHT, value=measure(-1, "kg"))


def test_no_clinical_status_field():
    assert not any(n in BodyMeasurement.model_fields for n in ("status_label", "diagnosis", "risk", "category"))


def test_every_field_explicitly_classified():
    c = classifier_for(BodyMeasurement)
    assert [p for p in field_paths(BodyMeasurement) if c.explain("body", p)[1] is None] == []
