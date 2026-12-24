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


def synthetic_workout_json(
    start: datetime,
    *,
    seconds: int = 600,
    sport: str = "running",
    sub_sport: str | None = None,
    with_gps: bool = True,
    with_hr: bool = True,
    laps: int = 2,
    source_id: str = "file.json",
    tenant_id: str = "tenant-a",
    subject_id: str = "subject-1",
    record_key: str | None = None,
) -> bytes:
    """A fabricated activity plus workout (samples every 10 s, laps, optional route) as a ``koras-hc-import``
    JSON document. Format-neutral replacement for binary fixtures: everything is generated from parameters.

    The workout's ``activity_id`` is the ID the JSON importer will assign to the activity for the given
    tenant, subject and source, so the two records link up after import.
    """
    import json

    from koras_health_connect.abstractions.contracts import RecordScope
    from koras_health_connect.models import ActivityRecord, Provenance, SportType, TimeInterval, WorkoutRecord, measure
    from koras_health_connect.models.activity import CadenceSemantic, SwimEnvironment
    from koras_health_connect.models.values import Instant, ZoneStatus
    from koras_health_connect.models.workout import Lap, LapTrigger, Sample, TrackPoint
    from koras_health_connect.privacy.isolation import scoped_record_id

    def at(offset: float) -> Instant:
        return Instant(
            utc=start + timedelta(seconds=offset), zone_status=ZoneStatus.UTC_REPORTED, original_offset_minutes=0
        )

    kind = SportType(sport)
    speed = 3.0 if kind is SportType.RUNNING else 8.0
    cadence_semantic = {
        SportType.RUNNING: CadenceSemantic.STRIDES_PER_MINUTE,
        SportType.CYCLING: CadenceSemantic.RPM,
        SportType.SWIMMING: CadenceSemantic.STROKES_PER_MINUTE,
    }.get(kind, CadenceSemantic.UNKNOWN)
    key = record_key or start.strftime("%Y%m%dT%H%M%S")
    scope = RecordScope(tenant_id=tenant_id, subject_id=subject_id)
    activity_id = scoped_record_id(scope, source_id, f"activity:act-{key}")
    envelope = {
        "scope": scope,
        "record_id": scoped_record_id(scope, source_id, "placeholder"),
        "provenance": Provenance(
            source_id=source_id,
            source_namespace=source_id,
            source_record_id="placeholder",
            adapter_id="testing.fixtures",
            adapter_version="1",
            sdk_version="0",
            ingested_at=start,
        ),
    }
    samples, route = [], []
    for i, s in enumerate(range(0, seconds + 1, 10)):
        running = kind is SportType.RUNNING
        samples.append(
            Sample(
                time=at(s),
                heart_rate=float(140 + (i % 10)) if with_hr else None,
                power=250.0 if kind is SportType.CYCLING else None,
                cadence=85.0 if running else 90.0,
                speed=speed,
                distance=s * speed,
                altitude=200 + i * 0.5,
                temperature=18.0,
                vertical_oscillation_mm=85.0 if running else None,
                ground_contact_time_ms=240.0 if running else None,
            )
        )
        if with_gps:
            route.append(
                TrackPoint(time=at(s), latitude=10.0 + i * 0.0001, longitude=-30.0 + i * 0.0001, altitude=200 + i * 0.5)
            )
    lap_len = seconds // laps
    lap_items = [
        Lap(
            index=k,
            interval=TimeInterval(start=at(k * lap_len), end=at((k + 1) * lap_len)),
            trigger=LapTrigger.DISTANCE if k < laps - 1 else LapTrigger.SESSION_END,
            elapsed_time=measure(lap_len, "s"),
            moving_time=measure(lap_len, "s"),
            distance=measure(lap_len * speed, "m"),
            energy=measure(50, "kcal"),
            avg_heart_rate=measure(145 if with_hr else None, "bpm"),
            max_heart_rate=measure(160 if with_hr else None, "bpm"),
            avg_speed=measure(speed, "m/s"),
        )
        for k in range(laps)
    ]
    indoor = sub_sport in {"treadmill", "indoor_cycling", "lap_swimming"} if sub_sport else None
    swim_env = None
    if kind is SportType.SWIMMING:
        swim_env = SwimEnvironment.OPEN_WATER if sub_sport == "open_water" else SwimEnvironment.POOL
    activity = ActivityRecord(
        **envelope,
        interval=TimeInterval(start=at(0), end=at(seconds)),
        sport=kind,
        source_sport=sport,
        sub_sport=sub_sport,
        indoor=indoor,
        elapsed_time=measure(seconds, "s"),
        moving_time=measure(seconds - 20, "s"),
        distance=measure(seconds * speed, "m"),
        total_energy=measure(120, "kcal"),
        avg_heart_rate=measure(147 if with_hr else None, "bpm"),
        max_heart_rate=measure(165 if with_hr else None, "bpm"),
        avg_speed=measure(speed, "m/s"),
        max_speed=measure(round(speed * 1.2, 6), "m/s"),
        avg_power=measure(250 if kind is SportType.CYCLING else None, "W"),
        avg_cadence=measure(85, "strides/min" if cadence_semantic is CadenceSemantic.STRIDES_PER_MINUTE else "rpm"),
        cadence_semantic=cadence_semantic,
        total_ascent=measure(15, "m"),
        total_descent=measure(14, "m"),
        swim_environment=swim_env,
    )
    workout = WorkoutRecord(
        **envelope,
        interval=TimeInterval(start=at(0), end=at(seconds)),
        activity_id=activity_id,
        cadence_semantic=cadence_semantic,
        laps=tuple(lap_items),
        samples=tuple(samples),
        route=tuple(route),
    )
    strip = {"scope", "record_id", "provenance", "quality", "schema_version"}

    def body(record: ActivityRecord | WorkoutRecord) -> dict[str, object]:
        return {k: v for k, v in record.to_json_dict().items() if k not in strip}

    doc = {
        "format": "koras-hc-import",
        "version": "1.0",
        "records": [
            {"source_record_id": f"act-{key}", "record": body(activity)},
            {"source_record_id": f"wkt-{key}", "record": body(workout)},
        ],
    }
    return json.dumps(doc).encode()
