import json

import pytest

from koras_health_connect.core.config import FileLimits
from koras_health_connect.core.errors import ContractValidationError, LimitExceededError
from koras_health_connect.file_import import import_file
from koras_health_connect.models import ActivityRecord, SportType, WorkoutRecord
from koras_health_connect.privacy.sensitive import project, safe_summary
from koras_health_connect.testing.fixtures import XXE_GPX, synthetic_gpx
from tests.support.factories import ctx

pytestmark = pytest.mark.feature("HC-SDK-013")
GPX = ctx(source="file.gpx")


def test_valid_multisegment_gpx_maps_track_time_elevation_without_fabrication():
    r = import_file(GPX, data=synthetic_gpx(points=10, segments=3))
    a = next(x for x in r.records if isinstance(x, ActivityRecord))
    w = next(x for x in r.records if isinstance(x, WorkoutRecord))
    assert a.sport is SportType.RUNNING and len(w.route) == 30 and len(w.samples) == 30
    assert w.route[0].altitude == 100.0 and w.samples[0].heart_rate == 130.0 and w.samples[0].cadence == 85.0
    assert a.distance.status.value == "missing" and a.total_energy.status.value == "missing"
    assert (a.interval.end.utc - a.interval.start.utc).total_seconds() == 290
    assert any(i.code == "MULTIPLE_SEGMENTS_MERGED" for i in r.issues)


def test_missing_time_rejected_and_missing_type_is_unknown():
    r = import_file(GPX, data=synthetic_gpx(with_time=False))
    assert r.records == () and any(i.code == "NO_TIMESTAMPS" for i in r.issues)
    r2 = import_file(GPX, data=synthetic_gpx(sport=None, with_hr=False))
    a = next(x for x in r2.records if isinstance(x, ActivityRecord))
    assert a.sport is SportType.UNKNOWN
    assert all(s.heart_rate is None for s in next(x for x in r2.records if isinstance(x, WorkoutRecord)).samples)


def test_gpx_1_0_namespace_and_invalid_coordinates():
    data = synthetic_gpx(points=3, segments=1).replace(
        b"http://www.topografix.com/GPX/1/1", b"http://www.topografix.com/GPX/1/0"
    )
    data = data.replace(b'lat="10.000000"', b'lat="95.0"')
    r = import_file(GPX, data=data)
    w = next(x for x in r.records if isinstance(x, WorkoutRecord))
    assert len(w.route) == 2 and any(i.code == "INVALID_COORDINATE" for i in r.issues)


@pytest.mark.parametrize("bad", [XXE_GPX, b"<gpx><trk>", b'<?xml version="1.0"?><gpx><trk></gpx>'])
def test_xxe_and_malformed_xml_fail(bad):
    with pytest.raises(ContractValidationError):
        import_file(GPX, data=bad)


def test_element_and_size_limits():
    data = synthetic_gpx(points=200, segments=2)
    with pytest.raises(LimitExceededError):
        import_file(GPX, data=data, limits=FileLimits(max_xml_elements=100))
    with pytest.raises(LimitExceededError):
        import_file(GPX, data=data, limits=FileLimits(max_bytes=1000))


def test_precise_route_protected_in_projection_and_summary():
    r = import_file(GPX, data=synthetic_gpx(points=5, segments=1))
    w = next(x for x in r.records if isinstance(x, WorkoutRecord))
    assert "route" not in project(w) and "10.0001" not in json.dumps(safe_summary(w))


def test_routes_and_waypoints_reported():
    data = synthetic_gpx(points=2, segments=1).replace(
        b"<trk>", b'<wpt lat="1" lon="1"/><rte><rtept lat="1" lon="1"/></rte><trk>'
    )
    codes = {i.code for i in import_file(GPX, data=data).issues}
    assert {"ROUTES_SKIPPED", "WAYPOINTS_SKIPPED"} <= codes
