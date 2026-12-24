import pytest

from koras_health_connect.models import ObservationKind
from koras_health_connect.normalization.metrics import comparable
from tests.unit.metrics.w3_helpers import codes, obs, status

pytestmark = pytest.mark.feature("HC-SDK-034")


def test_methods_preserved_and_not_interchangeable():
    rmssd = obs("hrv", 45, "hrv_ms", method="rmssd")
    sdnn = obs("hrv", 60, "hrv_ms", rid="s", method="sdnn")
    assert status(rmssd) == "valid" and not comparable(rmssd, sdnn)
    assert comparable(rmssd, obs("hrv", 47, "hrv_ms", rid="r2", method="RMSSD"))


def test_unknown_method_marked_and_units_enforced():
    assert "METHOD_UNKNOWN" in codes(obs("hrv", 45, "hrv_ms"))
    assert "HRV_METHOD_UNRECOGNIZED" in codes(obs("hrv", 45, "hrv_ms", method="vendor-x"))
    assert "METRIC_UNIT_MISMATCH" in codes(obs("hrv", 0.045, "s", method="rmssd"))


def test_window_required():
    assert "WINDOW_MISSING" in codes(obs("hrv", 45, "hrv_ms", method="rmssd", kind=ObservationKind.SAMPLE, end=None))


def test_methodless_hrv_is_comparable_with_nothing_and_impossible_values_invalid():
    a = obs("hrv", 45, "hrv_ms", rid="m1")
    b = obs("hrv", 45, "hrv_ms", rid="m2")
    assert not comparable(a, b)  # unknown methods are never equated
    assert status(obs("hrv", -40, "hrv_ms", rid="neg", method="rmssd")) == "invalid"
