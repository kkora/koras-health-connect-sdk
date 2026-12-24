"""GPX import (HC-SDK-013).

Each ``<trk>`` becomes an ``ActivityRecord`` (sport from ``<type>`` when present, else UNKNOWN)
plus a ``WorkoutRecord`` holding the route (all segments, in order) and samples (time, elevation
and, from the public Garmin TrackPointExtension schema, heart rate and cadence). Fields not in
the file are never fabricated: no distance or energy is computed. Tracks without timestamps are
rejected (an activity needs a time). Routes and waypoints are reported and skipped.
"""

from __future__ import annotations

import math
from xml.etree.ElementTree import Element

from koras_health_connect._version import __version__
from koras_health_connect.core.errors import ContractValidationError
from koras_health_connect.file_import.base import ImportContext, IssueSeverity
from koras_health_connect.file_import.xml_common import children, descendants, local, number, parse_xml, text
from koras_health_connect.models import (
    ActivityRecord,
    CanonicalRecord,
    Sample,
    TimeInterval,
    TrackPoint,
    WorkoutRecord,
)
from koras_health_connect.models.provenance import TransformationStep
from koras_health_connect.models.values import Instant
from koras_health_connect.normalization.sports import map_sport
from koras_health_connect.normalization.timezones import parse_timestamp
from koras_health_connect.privacy.isolation import scoped_record_id

STEP = TransformationStep(step="normalize.gpx", component="file_import.gpx", component_version=__version__)
_EXT_HR = ("hr",)
_EXT_CAD = ("cad",)


def _time(raw: str | None) -> Instant | None:
    if raw is None:
        return None
    try:
        return parse_timestamp(raw)
    except ContractValidationError:
        return None


def _ext_value(pt: Element, names: tuple[str, ...]) -> float | None:
    ext = next((c for c in pt if local(c.tag) == "extensions"), None)
    if ext is None:
        return None
    for d in ext.iter():
        if local(d.tag) in names and d.text:
            try:
                value = float(d.text.strip())
            except ValueError:
                return None
            return value if math.isfinite(value) else None
    return None


def parse_gpx(ic: ImportContext, data: bytes) -> list[CanonicalRecord]:
    root = parse_xml(ic, data)
    if local(root.tag) != "gpx":
        raise ContractValidationError("Root element is not gpx.", code="HC-VAL-003")
    out: list[CanonicalRecord] = []
    if any(True for _ in children(root, "rte")):
        ic.issues.add("ROUTES_SKIPPED", "rte", IssueSeverity.WARNING)
    if any(True for _ in children(root, "wpt")):
        ic.issues.add("WAYPOINTS_SKIPPED", "wpt", IssueSeverity.WARNING)
    for t_idx, trk in enumerate(children(root, "trk")):
        try:
            ic.deadline.check()
            label = text(trk, "type")
            sport, sub = map_sport("gpx", label)
            points: list[TrackPoint] = []
            samples: list[Sample] = []
            segments = 0
            for s_idx, seg in enumerate(children(trk, "trkseg")):
                segments += 1
                for p_idx, pt in enumerate(children(seg, "trkpt")):
                    loc = f"trk:{t_idx}/seg:{s_idx}/pt:{p_idx}"
                    try:
                        lat, lon = float(pt.get("lat", "nan")), float(pt.get("lon", "nan"))
                    except ValueError:
                        lat = lon = float("nan")
                    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                        ic.issues.add("INVALID_COORDINATE", loc, IssueSeverity.WARNING)
                        continue
                    ele = number(pt, "ele")
                    when = _time(text(pt, "time"))
                    points.append(TrackPoint(time=when, latitude=lat, longitude=lon, altitude=ele))
                    if when is not None:
                        samples.append(
                            Sample(
                                time=when,
                                altitude=ele,
                                heart_rate=_ext_value(pt, _EXT_HR),
                                cadence=_ext_value(pt, _EXT_CAD),
                            )
                        )
                    if len(points) > ic.limits.max_records:
                        raise ContractValidationError("Too many track points.", code="HC-VAL-002")
            if not points:
                ic.issues.add("EMPTY_TRACK", f"trk:{t_idx}", IssueSeverity.WARNING)
                continue
            times = [p.time for p in points if p.time is not None]
            if not times:
                ic.issues.add("NO_TIMESTAMPS", f"trk:{t_idx}", IssueSeverity.ERROR)
                continue
            if len(times) < len(points):
                ic.issues.add("MISSING_POINT_TIMES", f"trk:{t_idx}", IssueSeverity.WARNING)
            start = min(times, key=lambda i: i.sort_key())
            end = max(times, key=lambda i: i.sort_key())
            interval = TimeInterval(start=start, end=end)
            aloc = f"trk:{t_idx}"
            act_id = scoped_record_id(ic.ctx.scope, ic.ctx.source_id, ic.source_record_id(aloc))
            wid = scoped_record_id(ic.ctx.scope, ic.ctx.source_id, ic.source_record_id(f"{aloc}/workout"))
            out.append(
                ActivityRecord(
                    record_id=act_id,
                    scope=ic.ctx.scope,
                    provenance=ic.provenance(aloc, STEP),
                    interval=interval,
                    sport=sport,
                    source_sport=label,
                    sub_sport=sub,
                    workout_id=wid,
                )
            )
            ic.count_record()
            out.append(
                WorkoutRecord(
                    record_id=wid,
                    scope=ic.ctx.scope,
                    provenance=ic.provenance(f"{aloc}/workout", STEP),
                    interval=interval,
                    activity_id=act_id,
                    route=tuple(points),
                    samples=tuple(samples),
                )
            )
            ic.count_record()
            if segments > 1:
                ic.issues.add("MULTIPLE_SEGMENTS_MERGED", aloc, IssueSeverity.WARNING)
        except (ValueError, ArithmeticError):
            ic.issues.add("TRACK_INVALID", f"trk:{t_idx}")

    if not out and not any(True for _ in descendants(root, "trk")):
        ic.issues.add("NO_TRACKS", "gpx", IssueSeverity.ERROR)
    return out
