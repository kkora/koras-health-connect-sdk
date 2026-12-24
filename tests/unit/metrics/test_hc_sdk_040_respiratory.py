import pytest

from koras_health_connect.models import ObservationKind, ValueStatus
from tests.unit.metrics.w3_helpers import codes, obs, status

pytestmark = pytest.mark.feature("HC-SDK-040")


def test_breaths_per_minute_with_source_and_window():
    sleep_rr = obs("respiratory_rate", 14.5, "breaths/min", context={"window": "sleep"})
    assert status(sleep_rr) == "valid" and sleep_rr.context["window"] == "sleep"
    act = obs("respiratory_rate", 30, "brpm", rid="a", kind=ObservationKind.SAMPLE, end=None)
    assert act.value.unit == "breaths/min"


def test_invalid_and_missing_never_inferred():
    assert "OUT_OF_RANGE" in codes(obs("respiratory_rate", 150, "breaths/min"))
    assert obs("respiratory_rate").value.status is ValueStatus.MISSING
    assert "METRIC_UNIT_MISMATCH" in codes(obs("respiratory_rate", 14, "bpm"))
