import pytest

from koras_health_connect.models import ObservationKind
from koras_health_connect.normalization.metrics import comparable
from tests.unit.metrics.w3_helpers import SCALE_100, codes, obs, status

pytestmark = pytest.mark.feature("HC-SDK-046")


def test_source_specific_load_types_not_equivalent():
    a = obs("training_load", 450, "score", method="vendor-acute-7d", scale=SCALE_100.validated_copy(maximum=2000))
    b = obs("training_load", 60, "score", rid="b", method="vendor-tss", scale=SCALE_100)
    assert status(a) == "valid" and not comparable(a, b) and a.provenance.source_id == "synthetic"


def test_missing_method_and_window_flagged_no_model_fill():
    assert "METHOD_UNKNOWN" in codes(obs("training_load", 100, "score", scale=SCALE_100))
    assert "WINDOW_MISSING" in codes(
        obs("training_load", 100, "score", method="m", scale=SCALE_100, kind=ObservationKind.SAMPLE, end=None)
    )
    assert obs("training_load", method="m", scale=SCALE_100).value.value is None


def test_overlapping_windows_kept_separate():
    scale = SCALE_100.validated_copy(maximum=1000)
    a = obs("training_load", 300, "score", method="m", scale=scale, end=7 * 86400)
    b = obs("training_load", 900, "score", rid="b", method="m", scale=scale, end=28 * 86400)
    assert a.interval != b.interval and a.record_id != b.record_id
