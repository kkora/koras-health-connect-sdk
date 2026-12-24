from datetime import UTC, datetime

import pytest

from koras_health_connect.file_import import import_file
from koras_health_connect.models import ActivityRecord, CadenceSemantic, SportType, ValueStatus, WorkoutRecord
from koras_health_connect.testing.fixtures import synthetic_tcx, synthetic_workout_json
from tests.support.factories import ctx
from tests.unit.metrics.w3_helpers import status

pytestmark = pytest.mark.feature("HC-SDK-028")


def records(**kw):
    r = import_file(
        ctx(source="file.json"), data=synthetic_workout_json(datetime(2026, 3, 1, tzinfo=UTC), sport="cycling", **kw)
    ).records
    return next(x for x in r if isinstance(x, ActivityRecord)), next(x for x in r if isinstance(x, WorkoutRecord))


def test_road_cycling_with_power_and_typed_units():
    a, w = records(sub_sport="road")
    assert a.sport is SportType.CYCLING and a.sub_sport == "road" and a.avg_power.unit == "W"
    assert a.avg_speed.unit == "m/s" and a.cadence_semantic is CadenceSemantic.RPM and w.samples[0].power == 250
    assert status(a) == "valid"


def test_indoor_cycling_without_gps_is_valid():
    a, w = records(sub_sport="indoor_cycling", with_gps=False)
    assert a.indoor is True and w.route == () and status(w) in ("valid", "warning")


def test_missing_power_stays_absent_and_provenance_typed():
    tcx = import_file(ctx(source="file.tcx"), data=synthetic_tcx(sport="Biking")).records
    a = next(x for x in tcx if isinstance(x, ActivityRecord))
    assert a.sport is SportType.CYCLING and a.avg_power.status is ValueStatus.MISSING
    assert a.provenance.source_id == "file.tcx" and a.provenance.lineage[0].step == "parse.tcx"
