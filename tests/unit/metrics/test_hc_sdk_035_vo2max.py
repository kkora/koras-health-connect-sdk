import pytest

from koras_health_connect.models import ValueStatus, WellnessObservation
from koras_health_connect.normalization.metrics import comparable
from tests.unit.metrics.w3_helpers import codes, obs, status

pytestmark = pytest.mark.feature("HC-SDK-035")


def test_units_method_context_retained():
    v = obs("vo2_max", 48.5, "mL/kg/min", method="device-estimate", context={"sport": "running"})
    assert status(v) == "valid" and v.context == {"sport": "running"} and v.value.unit == "mL/kg/min"


def test_incompatible_estimates_not_merged_and_missing_not_fabricated():
    a = obs("vo2_max", 48, "mL/kg/min", method="device-estimate")
    b = obs("vo2_max", 52, "mL/kg/min", rid="b", method="lab-test")
    assert not comparable(a, b)
    assert obs("vo2_max", method="device-estimate").value.status is ValueStatus.MISSING
    assert "METHOD_UNKNOWN" in codes(obs("vo2_max", 48, "mL/kg/min"))
    assert "METRIC_UNIT_MISMATCH" in codes(obs("vo2_max", 3.2, "L", method="x"))
    assert not any("estimate" in f for f in WellnessObservation.model_fields)
