"""Synthetic file fixtures (GPX, TCX, CSV, JSON) for tests and samples.

All content is fabricated. Coordinates are placed on an arbitrary point in the Atlantic Ocean.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

BASE = datetime(2026, 3, 1, 7, 0, tzinfo=UTC)


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def synthetic_gpx(
    *,
    points: int = 30,
    segments: int = 2,
    with_time: bool = True,
    sport: str | None = "running",
    with_hr: bool = True,
    start: datetime = BASE,
) -> bytes:
    segs = []
    n = 0
    for _s in range(segments):
        pts = []
        for _i in range(points):
            t = f"<time>{_iso(start + timedelta(seconds=10 * n))}</time>" if with_time else ""
            ext = (
                (
                    f"<extensions><gpxtpx:TrackPointExtension><gpxtpx:hr>{130 + n % 20}</gpxtpx:hr>"
                    f"<gpxtpx:cad>85</gpxtpx:cad></gpxtpx:TrackPointExtension></extensions>"
                )
                if with_hr
                else ""
            )
            coords = f'lat="{10 + n * 0.0001:.6f}" lon="{-30 + n * 0.0001:.6f}"'
            pts.append(f"<trkpt {coords}><ele>{100 + n * 0.2:.1f}</ele>{t}{ext}</trkpt>")
            n += 1
        segs.append("<trkseg>" + "".join(pts) + "</trkseg>")
    type_el = f"<type>{sport}</type>" if sport else ""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<gpx version="1.1" creator="koras-synthetic" xmlns="http://www.topografix.com/GPX/1/1" '
        'xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">'
        f"<trk><name>Synthetic</name>{type_el}{''.join(segs)}</trk></gpx>"
    ).encode()


def synthetic_tcx(
    *,
    laps: int = 2,
    points_per_lap: int = 20,
    sport: str = "Running",
    unknown_extension: bool = False,
    start: datetime = BASE,
    with_lap_calories: bool = True,
) -> bytes:
    lap_xml = []
    n = 0
    for k in range(laps):
        ls = start + timedelta(seconds=k * points_per_lap * 5)
        tps = []
        for _i in range(points_per_lap):
            extra = "<ns3:Foo>1</ns3:Foo>" if unknown_extension and n == 0 else ""
            tps.append(
                f"<Trackpoint><Time>{_iso(start + timedelta(seconds=5 * n))}</Time>"
                f"<Position><LatitudeDegrees>{10 + n * 0.0001:.6f}</LatitudeDegrees>"
                f"<LongitudeDegrees>{-30 + n * 0.0001:.6f}</LongitudeDegrees></Position>"
                f"<AltitudeMeters>{50 + n * 0.1:.1f}</AltitudeMeters><DistanceMeters>{n * 15.0:.1f}</DistanceMeters>"
                f"<HeartRateBpm><Value>{140 + n % 10}</Value></HeartRateBpm>"
                f"<Extensions><ns3:TPX><ns3:Speed>3.0</ns3:Speed><ns3:RunCadence>86</ns3:RunCadence>{extra}</ns3:TPX></Extensions>"
                "</Trackpoint>"
            )
            n += 1
        cal = "<Calories>40</Calories>" if with_lap_calories or k else ""
        lap_xml.append(
            f'<Lap StartTime="{_iso(ls)}"><TotalTimeSeconds>{points_per_lap * 5}</TotalTimeSeconds>'
            f"<DistanceMeters>{points_per_lap * 15.0}</DistanceMeters>{cal}"
            f"<AverageHeartRateBpm><Value>145</Value></AverageHeartRateBpm>"
            f"<MaximumHeartRateBpm><Value>158</Value></MaximumHeartRateBpm><Intensity>Active</Intensity>"
            f"<TriggerMethod>{'Distance' if k < laps - 1 else 'Manual'}</TriggerMethod>"
            f"<Track>{''.join(tps)}</Track></Lap>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2" '
        'xmlns:ns3="http://www.garmin.com/xmlschemas/ActivityExtension/v2">'
        f'<Activities><Activity Sport="{sport}"><Id>{_iso(start)}</Id>{"".join(lap_xml)}</Activity></Activities>'
        "</TrainingCenterDatabase>"
    ).encode()


XXE_GPX = (
    b'<?xml version="1.0"?><!DOCTYPE gpx [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
    b'<gpx version="1.1"><trk><name>&xxe;</name></trk></gpx>'
)
BILLION_LAUGHS_TCX = (
    b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;">'
    b"]><TrainingCenterDatabase><Activities>&lol2;</Activities></TrainingCenterDatabase>"
)
