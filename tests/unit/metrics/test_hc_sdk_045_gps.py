import json

import pytest
from pydantic import ValidationError

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Operation, Purpose
from koras_health_connect.file_import import import_file
from koras_health_connect.models import ActivityRecord, TrackPoint, WorkoutRecord
from koras_health_connect.normalization.metrics import route_summary
from koras_health_connect.normalization.quality import validate_record
from koras_health_connect.privacy.portability import Exporter, ExportFormat
from koras_health_connect.testing.fixtures import synthetic_gpx, synthetic_tcx
from tests.support.factories import ctx, grant, make_engine
from tests.support.records import envelope, instant

pytestmark = pytest.mark.feature("HC-SDK-045")


def workout(fmt, data):
    return next(r for r in import_file(ctx(source=f"file.{fmt}"), data=data).records if isinstance(r, WorkoutRecord))


def test_gpx_and_tcx_routes_with_elevation():
    for fmt, data in (("gpx", synthetic_gpx(points=5, segments=1)), ("tcx", synthetic_tcx(laps=1, points_per_lap=5))):
        w = workout(fmt, data)
        s = route_summary(w)
        assert s.points == 5 and s.timed_points == 5 and s.with_altitude == 5
        assert DataCategory.LOCATION in w.required_categories


def test_bounds_and_units():
    with pytest.raises(ValidationError):
        TrackPoint(latitude=-91, longitude=0)
    with pytest.raises(ValidationError):
        TrackPoint(latitude=0, longitude=181)
    tp = TrackPoint(latitude=1, longitude=1, altitude=-10.5, horizontal_accuracy=3)
    assert tp.altitude == -10.5


def test_missing_route_allowed_and_route_jumps_flagged():
    aid = ActivityRecord(**envelope("a")).record_id
    assert route_summary(WorkoutRecord(**envelope("w0"), activity_id=aid)).points == 0
    jump = WorkoutRecord(
        **envelope("w1"),
        activity_id=aid,
        route=(
            TrackPoint(time=instant(0), latitude=0.1, longitude=0.1),
            TrackPoint(time=instant(1), latitude=40, longitude=40),
        ),
    )
    assert "ROUTE_POINT_JUMP" in {i.code for i in validate_record(jump).issues}


def test_route_requires_location_scope_and_is_absent_from_logs_and_default_export():
    w = workout("gpx", synthetic_gpx(points=5, segments=1))
    engine, *_ = make_engine(grant(source="file.gpx", categories=[DataCategory.WORKOUT]))
    exp = ctx(source="file.gpx", purpose=Purpose.EXPORT, destination=Destination.USER_EXPORT)
    out = Exporter(engine).export(exp, [w], ExportFormat.JSON)
    assert "10.0001" not in out.content and "route" not in json.loads(out.content)["records"][0]
    assert not engine.decide(exp, Operation.EXPORT, [DataCategory.LOCATION]).allowed
    assert "latitude" not in json.dumps(route_summary(w).to_json_dict())
