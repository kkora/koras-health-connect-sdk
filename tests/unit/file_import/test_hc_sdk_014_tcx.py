import pytest

from koras_health_connect.core.config import FileLimits
from koras_health_connect.core.errors import ContractValidationError, LimitExceededError
from koras_health_connect.file_import import import_file
from koras_health_connect.models import ActivityRecord, CadenceSemantic, SportType, WorkoutRecord
from koras_health_connect.testing.fixtures import BILLION_LAUGHS_TCX, XXE_GPX, synthetic_tcx
from tests.support.factories import ctx

pytestmark = pytest.mark.feature("HC-SDK-014")
TCX = ctx(source="file.tcx")


def test_multilap_tcx_maps_sport_laps_time_and_measurements_with_provenance():
    r = import_file(TCX, data=synthetic_tcx(laps=3))
    a = next(x for x in r.records if isinstance(x, ActivityRecord))
    w = next(x for x in r.records if isinstance(x, WorkoutRecord))
    assert a.sport is SportType.RUNNING and a.cadence_semantic is CadenceSemantic.STRIDES_PER_MINUTE
    assert len(w.laps) == 3 and [lap.trigger.value for lap in w.laps] == ["distance", "distance", "manual"]
    assert a.elapsed_time.value == 300 and a.distance.value == 900 and a.total_energy.value == 120
    assert [s.step for s in a.provenance.lineage] == ["parse.tcx", "normalize.tcx", "aggregate.lap_totals"]
    assert len(w.samples) == 60 and w.samples[0].speed == 3.0 and w.samples[0].cadence == 86
    assert len(w.route) == 60 and w.laps[0].avg_heart_rate.value == 145


def test_absent_lap_totals_not_summed_or_invented():
    r = import_file(TCX, data=synthetic_tcx(laps=2, with_lap_calories=False))
    a = next(x for x in r.records if isinstance(x, ActivityRecord))
    assert a.total_energy.status.value == "missing" and a.distance.value == 600


def test_unknown_extension_tagged_but_import_continues():
    r = import_file(TCX, data=synthetic_tcx(unknown_extension=True))
    assert any(i.code == "UNSUPPORTED_EXTENSION" for i in r.issues) and len(r.records) == 2


@pytest.mark.parametrize(
    "bad",
    [BILLION_LAUGHS_TCX, b"<TrainingCenterDatabase><Activities>", XXE_GPX.replace(b"gpx", b"TrainingCenterDatabase")],
)
def test_malicious_and_malformed_xml_denied(bad):
    with pytest.raises(ContractValidationError):
        import_file(TCX, data=bad)


def test_size_limits_and_other_sport():
    with pytest.raises(LimitExceededError):
        import_file(TCX, data=synthetic_tcx(laps=5, points_per_lap=200), limits=FileLimits(max_xml_elements=500))
    r = import_file(TCX, data=synthetic_tcx(sport="Other", laps=1))
    assert next(x for x in r.records if isinstance(x, ActivityRecord)).sport is SportType.OTHER


def test_missing_activities_reported():
    r = import_file(TCX, data=b'<?xml version="1.0"?><TrainingCenterDatabase></TrainingCenterDatabase>')
    assert r.records == () and r.issues[0].code == "NO_ACTIVITIES"
