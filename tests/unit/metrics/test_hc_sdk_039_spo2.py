import pytest

from koras_health_connect.models import ObservationKind, ValueStatus
from tests.unit.metrics.w3_helpers import codes, obs, status

pytestmark = pytest.mark.feature("HC-SDK-039")


def test_percent_unit_and_range():
    assert status(obs("blood_oxygen", 97, "%", kind=ObservationKind.SAMPLE, end=None)) == "valid"
    assert "OUT_OF_RANGE" in codes(obs("blood_oxygen", 120, "%"))
    assert "OUT_OF_RANGE" in codes(obs("blood_oxygen", 20, "%"))
    assert "METRIC_UNIT_MISMATCH" in codes(obs("blood_oxygen", 97, "count"))


def test_missing_samples_and_quality_flags_without_alerts():
    assert obs("blood_oxygen").value.status is ValueStatus.MISSING
    assert not any("ALERT" in c or "HYPOX" in c for c in codes(obs("blood_oxygen", 85, "%")))
