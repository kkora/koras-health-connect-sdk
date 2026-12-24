"""TCX import (HC-SDK-014).

``Activity`` → ``ActivityRecord`` (sport from the ``Sport`` attribute) and a ``WorkoutRecord`` with
laps (``StartTime``, totals, heart rate, trigger) and trackpoints (time, position, altitude,
distance, heart rate, cadence; speed/power/run cadence from the public ActivityExtension v2
schema). TCX has no session totals: activity totals are the sum of reported lap totals, recorded
as an explicit lineage step, and only when every lap reports the value. Unknown extension
elements are tagged as issues; nothing is fabricated.
"""

from __future__ import annotations

import math
from xml.etree.ElementTree import Element

from koras_health_connect._version import __version__
from koras_health_connect.core.errors import ContractValidationError
from koras_health_connect.file_import.base import ImportContext, IssueSeverity
from koras_health_connect.file_import.xml_common import child, children, local, number, parse_xml, text
from koras_health_connect.models import (
    ActivityRecord,
    CadenceSemantic,
    CanonicalRecord,
    Lap,
    LapTrigger,
    MeasuredValue,
    Sample,
    SportType,
    TimeInterval,
    TrackPoint,
    WorkoutRecord,
    measure,
)
from koras_health_connect.models.provenance import TransformationStep
from koras_health_connect.models.values import Instant
from koras_health_connect.normalization.sports import map_sport
from koras_health_connect.normalization.timezones import parse_timestamp
from koras_health_connect.privacy.isolation import scoped_record_id

STEP = TransformationStep(step="normalize.tcx", component="file_import.tcx", component_version=__version__)
SUM_STEP = TransformationStep(
    step="aggregate.lap_totals",
    component="file_import.tcx",
    component_version=__version__,
    note="activity totals = sum of reported lap totals",
)
TRIGGERS = {
    "manual": LapTrigger.MANUAL,
    "distance": LapTrigger.DISTANCE,
    "location": LapTrigger.POSITION,
    "time": LapTrigger.TIME,
    "heartrate": LapTrigger.HEART_RATE,
}
KNOWN_EXT = {
    "TPX",
    "Speed",
    "Watts",
    "RunCadence",
    "LX",
    "AvgSpeed",
    "AvgRunCadence",
    "AvgWatts",
    "MaxBikeCadence",
    "Steps",
    "MaxRunCadence",
    "MaxWatts",
}


def _time(raw: str | None) -> Instant | None:
    if raw is None:
        return None
    try:
        return parse_timestamp(raw)
    except ContractValidationError:
        return None


def _mv(value: float | None, unit: str) -> MeasuredValue:
    if value is None:
        return MeasuredValue.missing()
    if value < 0 or value > 1e9:
        return MeasuredValue.invalid(None, unit)
    return measure(value, unit)


def _extensions(ic: ImportContext, el: Element, loc: str) -> dict[str, float]:
    found: dict[str, float] = {}
    ext = child(el, "Extensions")
    if ext is None:
        return found
    for d in ext.iter():
        name = local(d.tag)
        if name == "Extensions":
            continue
        if name not in KNOWN_EXT:
            ic.issues.add("UNSUPPORTED_EXTENSION", loc, IssueSeverity.WARNING)
            continue
        if d.text and d.text.strip():
            try:
                value = float(d.text.strip())
            except ValueError:
                value = float("nan")
            if math.isfinite(value) and value >= 0:
                found[name] = value
            else:
                ic.issues.add("INVALID_EXTENSION_VALUE", loc, IssueSeverity.WARNING)
    return found


def _summed(vals: list[float | None], unit: str, steps: list[TransformationStep]) -> MeasuredValue:
    """Sum lap totals only if every lap reported the value; record the aggregation in lineage."""
    if not vals or any(v is None for v in vals):
        return MeasuredValue.missing()
    if SUM_STEP not in steps:
        steps.append(SUM_STEP)
    return measure(sum(v for v in vals if v is not None), unit)


def _cadence(sport: SportType) -> CadenceSemantic:
    if sport is SportType.CYCLING:
        return CadenceSemantic.RPM
    if sport is SportType.RUNNING:
        return CadenceSemantic.STRIDES_PER_MINUTE
    return CadenceSemantic.UNKNOWN


def parse_tcx(ic: ImportContext, data: bytes) -> list[CanonicalRecord]:
    root = parse_xml(ic, data)
    if local(root.tag) != "TrainingCenterDatabase":
        raise ContractValidationError("Root element is not TrainingCenterDatabase.", code="HC-VAL-003")
    activities_el = child(root, "Activities")
    out: list[CanonicalRecord] = []
    if activities_el is None:
        ic.issues.add("NO_ACTIVITIES", "tcx", IssueSeverity.ERROR)
        return out
    for a_idx, act in enumerate(children(activities_el, "Activity")):
        try:
            ic.deadline.check()
            aloc = f"activity:{a_idx}"
            label = act.get("Sport")
            sport, sub = map_sport("tcx", label)
            laps: list[Lap] = []
            samples: list[Sample] = []
            route: list[TrackPoint] = []
            lap_els = list(children(act, "Lap"))
            totals: dict[str, list[float | None]] = {"time": [], "dist": [], "cal": []}
            for l_idx, lap_el in enumerate(lap_els):
                lloc = f"{aloc}/lap:{l_idx}"
                start = _time(lap_el.get("StartTime"))
                if start is None:
                    ic.issues.add("LAP_WITHOUT_START", lloc)
                    for values in totals.values():  # a skipped lap makes every activity total unknown
                        values.append(None)
                    continue
                secs = number(lap_el, "TotalTimeSeconds")
                dist = number(lap_el, "DistanceMeters")
                cal = number(lap_el, "Calories")
                totals["time"].append(secs)
                totals["dist"].append(dist)
                totals["cal"].append(cal)
                lx = _extensions(ic, lap_el, lloc)
                trig = (text(lap_el, "TriggerMethod") or "").lower()
                end = None  # TotalTimeSeconds is timer time; a lap end is not derived from it
                laps.append(
                    Lap(
                        index=len(laps),
                        interval=TimeInterval(start=start, end=end),
                        trigger=TRIGGERS.get(trig, LapTrigger.UNKNOWN),
                        elapsed_time=_mv(secs, "s"),
                        distance=_mv(dist, "m"),
                        energy=_mv(cal, "kcal"),
                        avg_heart_rate=_mv(number(lap_el, "AverageHeartRateBpm", "Value"), "bpm"),
                        max_heart_rate=_mv(number(lap_el, "MaximumHeartRateBpm", "Value"), "bpm"),
                        avg_speed=_mv(lx.get("AvgSpeed"), "m/s"),
                        avg_power=_mv(lx.get("AvgWatts"), "W"),
                        avg_cadence=_mv(
                            number(lap_el, "Cadence") if sport is SportType.CYCLING else lx.get("AvgRunCadence"),
                            "rpm" if sport is SportType.CYCLING else "strides/min",
                        ),
                    )
                )
                for t_idx, tp in enumerate(
                    e for track in children(lap_el, "Track") for e in children(track, "Trackpoint")
                ):
                    ploc = f"{lloc}/tp:{t_idx}"
                    when = _time(text(tp, "Time"))
                    if when is None:
                        ic.issues.add("TRACKPOINT_WITHOUT_TIME", ploc, IssueSeverity.WARNING)
                        continue
                    tpx = _extensions(ic, tp, ploc)
                    alt = number(tp, "AltitudeMeters")
                    cad = number(tp, "Cadence") if sport is SportType.CYCLING else tpx.get("RunCadence")
                    samples.append(
                        Sample(
                            time=when,
                            heart_rate=number(tp, "HeartRateBpm", "Value"),
                            distance=number(tp, "DistanceMeters"),
                            altitude=alt,
                            cadence=cad,
                            speed=tpx.get("Speed"),
                            power=tpx.get("Watts"),
                        )
                    )
                    lat, lon = number(tp, "Position", "LatitudeDegrees"), number(tp, "Position", "LongitudeDegrees")
                    if lat is not None and lon is not None:
                        if -90 <= lat <= 90 and -180 <= lon <= 180:
                            route.append(TrackPoint(time=when, latitude=lat, longitude=lon, altitude=alt))
                        else:
                            ic.issues.add("INVALID_COORDINATE", ploc, IssueSeverity.WARNING)
                    if len(samples) > ic.limits.max_records:
                        raise ContractValidationError("Too many trackpoints.", code="HC-VAL-002")
            start = _time(text(act, "Id")) or (laps[0].interval.start if laps else None)
            if start is None:
                ic.issues.add("ACTIVITY_WITHOUT_TIME", aloc)
                continue
            # The activity end is the last observed trackpoint time (not derived from lap timer totals).
            end = max((smp.time for smp in samples), key=lambda i: i.utc) if samples else None
            if end is not None and end.utc < start.utc:
                end = None
            steps = [STEP]

            elapsed = _summed(totals["time"], "s", steps)
            distance = _summed(totals["dist"], "m", steps)
            energy = _summed(totals["cal"], "kcal", steps)
            interval = TimeInterval(start=start, end=end)
            act_id = scoped_record_id(ic.ctx.scope, ic.ctx.source_id, ic.source_record_id(aloc))
            wid = scoped_record_id(ic.ctx.scope, ic.ctx.source_id, ic.source_record_id(f"{aloc}/workout"))
            out.append(
                ActivityRecord(
                    record_id=act_id,
                    scope=ic.ctx.scope,
                    provenance=ic.provenance(aloc, *steps),
                    interval=interval,
                    sport=sport,
                    source_sport=label,
                    sub_sport=sub,
                    elapsed_time=elapsed,
                    distance=distance,
                    total_energy=energy,
                    cadence_semantic=_cadence(sport),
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
                    laps=tuple(laps),
                    samples=tuple(samples),
                    route=tuple(route),
                    cadence_semantic=_cadence(sport),
                )
            )
            ic.count_record()
        except (ValueError, ArithmeticError):
            ic.issues.add("ACTIVITY_INVALID", f"activity:{a_idx}")
    return out
