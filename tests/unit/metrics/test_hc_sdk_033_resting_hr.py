import pytest

from koras_health_connect.models import ObservationKind
from koras_health_connect.normalization.metrics import comparable
from tests.unit.metrics.w3_helpers import codes, obs, status

pytestmark = pytest.mark.feature("HC-SDK-033")


def test_resting_and_workout_heart_rate_distinct_with_window_and_method():
    rhr = obs("resting_heart_rate", 52, "bpm", method="overnight-minimum", end=86400)
    hr = obs("heart_rate", 140, "bpm", rid="h", kind=ObservationKind.SAMPLE, end=None)
    assert status(rhr) == "valid" and rhr.metric != hr.metric and not comparable(rhr, hr)


def test_unknown_method_explicit_and_sample_kind_rejected():
    assert "METHOD_UNKNOWN" in codes(obs("resting_heart_rate", 52, "bpm", end=86400))
    assert "METRIC_KIND_UNEXPECTED" in codes(
        obs("resting_heart_rate", 52, "bpm", kind=ObservationKind.SAMPLE, end=None)
    )


def test_source_differences_not_merged():
    a = obs("resting_heart_rate", 52, "bpm", method="m", end=86400)
    b = obs("resting_heart_rate", 55, "bpm", rid="b", method="m", source="file.csv", end=86400)
    assert not comparable(a, b)
