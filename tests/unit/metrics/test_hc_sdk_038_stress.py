import pytest

from koras_health_connect.models import ObservationKind, WellnessObservation
from koras_health_connect.normalization.metrics import comparable
from tests.unit.metrics.w3_helpers import SCALE_5, SCALE_100, codes, obs, status

pytestmark = pytest.mark.feature("HC-SDK-038")


def test_raw_scale_and_timestamp_preserved_no_equivalence():
    a = obs("stress", 35, "score", scale=SCALE_100)
    b = obs("stress", 2, "score", rid="b", scale=SCALE_5, source="file.csv")
    assert status(a) == "valid" and a.scale.maximum == 100 and a.interval.start.utc is not None
    assert not comparable(a, b)


def test_missing_window_allowed_but_unsupported_units_rejected():
    assert status(obs("stress", 35, "score", scale=SCALE_100, kind=ObservationKind.SAMPLE, end=None)) in (
        "valid",
        "warning",
    )
    assert "METRIC_UNIT_MISMATCH" in codes(obs("stress", 35, "%", scale=SCALE_100))
    assert not any("diagnos" in n or "anxiety" in n for n in WellnessObservation.model_fields)
