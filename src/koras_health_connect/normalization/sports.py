"""Shared sport vocabulary across source formats (HC-SDK-026..031).

Maps source-specific sport labels (TCX ``Sport`` attribute, GPX ``<type>``,
tabular labels) to ``SportType`` plus a sub-sport label. Unknown labels map to OTHER (label kept)
or UNKNOWN (no label) — never guessed. Walking and hiking are never merged into running.
"""

from __future__ import annotations

from koras_health_connect.models.activity import SportType

_COMMON: dict[str, SportType] = {
    "running": SportType.RUNNING,
    "run": SportType.RUNNING,
    "trail_running": SportType.RUNNING,
    "treadmill": SportType.RUNNING,
    "walking": SportType.WALKING,
    "walk": SportType.WALKING,
    "hiking": SportType.HIKING,
    "hike": SportType.HIKING,
    "cycling": SportType.CYCLING,
    "biking": SportType.CYCLING,
    "bike": SportType.CYCLING,
    "ride": SportType.CYCLING,
    "indoor_cycling": SportType.CYCLING,
    "swimming": SportType.SWIMMING,
    "swim": SportType.SWIMMING,
    "pool_swim": SportType.SWIMMING,
    "open_water_swim": SportType.SWIMMING,
    "strength": SportType.STRENGTH,
    "strength_training": SportType.STRENGTH,
    "weight_training": SportType.STRENGTH,
    "training": SportType.OTHER,  # too generic to map to a specific sport
    "multisport": SportType.MULTISPORT,
    "triathlon": SportType.MULTISPORT,
    "transition": SportType.TRANSITION,
    "rowing": SportType.ROWING,
    "row": SportType.ROWING,
}

#: Format-specific overrides applied before the common vocabulary.
_BY_FORMAT: dict[str, dict[str, SportType]] = {
    "tcx": {"other": SportType.OTHER, "biking": SportType.CYCLING},
    "gpx": {},
    "csv": {},
    "json": {},
}

#: Sub-sport labels implied by some sport labels.
_IMPLIED_SUB: dict[str, str] = {
    "trail_running": "trail",
    "treadmill": "treadmill",
    "indoor_cycling": "indoor_cycling",
    "pool_swim": "lap_swimming",
    "open_water_swim": "open_water",
}


def normalize_label(label: str | None) -> str | None:
    if label is None:
        return None
    text = label.strip().lower().replace(" ", "_").replace("-", "_")
    return text[:64] or None


def map_sport(fmt: str, label: str | None, sub_label: str | None = None) -> tuple[SportType, str | None]:
    """Return (sport, sub_sport label). Unknown non-empty labels → OTHER; empty → UNKNOWN."""
    key = normalize_label(label)
    sub = normalize_label(sub_label)
    if key is None or key == "unknown":
        return SportType.UNKNOWN, sub
    sport = _BY_FORMAT.get(fmt, {}).get(key) or _COMMON.get(key) or SportType.OTHER
    return sport, sub or _IMPLIED_SUB.get(key)
