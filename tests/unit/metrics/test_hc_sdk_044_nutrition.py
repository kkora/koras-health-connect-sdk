import pytest

from koras_health_connect.abstractions.contracts import DataCategory, Operation
from koras_health_connect.models import WellnessObservation
from tests.support.factories import ctx, grant, make_engine
from tests.unit.metrics.w3_helpers import codes, obs, status

pytestmark = pytest.mark.feature("HC-SDK-044")


def test_supplied_entries_with_units_and_meal_context():
    p = obs("nutrition_protein", 1.2, "oz", context={"meal": "breakfast"})
    assert round(p.value.value, 1) == 34.0 and p.value.original_unit == "oz" and status(p) == "valid"
    w = obs("hydration", 16, "fl_oz_us", rid="h")
    assert round(w.value.value) == 473 and w.data_category is DataCategory.NUTRITION


def test_missing_label_and_invalid_quantity():
    with pytest.raises(ValueError):
        obs("other", 5, "g")  # metric "other" requires a source label
    assert "NEGATIVE_QUANTITY" in codes(obs("nutrition_fat", -3, "g"))
    assert "METRIC_UNIT_MISMATCH" in codes(obs("nutrition_carbohydrate", 30, "kg"))
    assert not any("target" in f or "recommend" in f for f in WellnessObservation.model_fields)


def test_consent_refusal_denies_nutrition():
    engine, *_ = make_engine(grant(categories=[DataCategory.ACTIVITY]))
    assert not engine.decide(ctx(), Operation.STORE, [DataCategory.NUTRITION]).allowed
