"""Metric and imperial unit conversion (HC-SDK-066).

A central registry maps each supported unit to a dimension and a linear (or affine) conversion
to that dimension's canonical unit (ADR-004). Conversions are deterministic; incompatible or
unknown units raise ``UnitError`` (HC-VAL-005). Original values and units are never discarded:
``measure()`` returns a ``MeasuredValue`` carrying both.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from koras_health_connect.core.errors import UnitError


class Dimension(StrEnum):
    LENGTH = "length"
    SPEED = "speed"
    MASS = "mass"
    ENERGY = "energy"
    DURATION = "duration"
    HEART_RATE = "heart_rate"
    POWER = "power"
    CADENCE_RPM = "cadence_rpm"
    CADENCE_SPM = "cadence_spm"
    CADENCE_STRIDES = "cadence_strides"
    TEMPERATURE = "temperature"
    PERCENT = "percent"
    RESPIRATORY_RATE = "respiratory_rate"
    VOLUME = "volume"
    COUNT = "count"
    HRV = "hrv"
    VO2MAX = "vo2max"
    SCORE = "score"
    MASS_GRAMS = "mass_grams"


@dataclass(frozen=True, slots=True)
class UnitDef:
    dimension: Dimension
    factor: float  # canonical = value * factor + offset
    offset: float = 0.0


CANONICAL_UNITS: dict[Dimension, str] = {
    Dimension.LENGTH: "m",
    Dimension.SPEED: "m/s",
    Dimension.MASS: "kg",
    Dimension.ENERGY: "kcal",
    Dimension.DURATION: "s",
    Dimension.HEART_RATE: "bpm",
    Dimension.POWER: "W",
    Dimension.CADENCE_RPM: "rpm",
    Dimension.CADENCE_SPM: "spm",
    Dimension.CADENCE_STRIDES: "strides/min",
    Dimension.TEMPERATURE: "degC",
    Dimension.PERCENT: "%",
    Dimension.RESPIRATORY_RATE: "breaths/min",
    Dimension.VOLUME: "mL",
    Dimension.COUNT: "count",
    Dimension.HRV: "hrv_ms",  # milliseconds of inter-beat variability; distinct from duration "ms"
    Dimension.VO2MAX: "mL/kg/min",
    Dimension.SCORE: "score",
    Dimension.MASS_GRAMS: "g",
}

UNITS: dict[str, UnitDef] = {
    # length
    "m": UnitDef(Dimension.LENGTH, 1.0),
    "km": UnitDef(Dimension.LENGTH, 1000.0),
    "cm": UnitDef(Dimension.LENGTH, 0.01),
    "mi": UnitDef(Dimension.LENGTH, 1609.344),
    "yd": UnitDef(Dimension.LENGTH, 0.9144),
    "ft": UnitDef(Dimension.LENGTH, 0.3048),
    "in": UnitDef(Dimension.LENGTH, 0.0254),
    # speed
    "m/s": UnitDef(Dimension.SPEED, 1.0),
    "km/h": UnitDef(Dimension.SPEED, 1000.0 / 3600.0),
    "mph": UnitDef(Dimension.SPEED, 1609.344 / 3600.0),
    "ft/s": UnitDef(Dimension.SPEED, 0.3048),
    # mass
    "kg": UnitDef(Dimension.MASS, 1.0),
    "lb": UnitDef(Dimension.MASS, 0.45359237),
    "st": UnitDef(Dimension.MASS, 6.35029318),
    # nutrition mass (kept separate from body mass to avoid conflation)
    "g": UnitDef(Dimension.MASS_GRAMS, 1.0),
    "mg": UnitDef(Dimension.MASS_GRAMS, 0.001),
    "oz": UnitDef(Dimension.MASS_GRAMS, 28.349523125),
    # energy
    "kcal": UnitDef(Dimension.ENERGY, 1.0),
    "kJ": UnitDef(Dimension.ENERGY, 1.0 / 4.184),
    # duration
    "s": UnitDef(Dimension.DURATION, 1.0),
    "ms": UnitDef(Dimension.DURATION, 0.001),
    "min": UnitDef(Dimension.DURATION, 60.0),
    "h": UnitDef(Dimension.DURATION, 3600.0),
    # physiology / sensors
    "bpm": UnitDef(Dimension.HEART_RATE, 1.0),
    "W": UnitDef(Dimension.POWER, 1.0),
    "rpm": UnitDef(Dimension.CADENCE_RPM, 1.0),
    "spm": UnitDef(Dimension.CADENCE_SPM, 1.0),
    "strides/min": UnitDef(Dimension.CADENCE_STRIDES, 1.0),  # deliberately not convertible to spm
    "degC": UnitDef(Dimension.TEMPERATURE, 1.0),
    "degF": UnitDef(Dimension.TEMPERATURE, 5.0 / 9.0, -32.0 * 5.0 / 9.0),
    "%": UnitDef(Dimension.PERCENT, 1.0),
    "breaths/min": UnitDef(Dimension.RESPIRATORY_RATE, 1.0),
    "mL": UnitDef(Dimension.VOLUME, 1.0),
    "L": UnitDef(Dimension.VOLUME, 1000.0),
    "fl_oz_us": UnitDef(Dimension.VOLUME, 29.5735295625),
    "count": UnitDef(Dimension.COUNT, 1.0),
    "hrv_ms": UnitDef(Dimension.HRV, 1.0),
    "mL/kg/min": UnitDef(Dimension.VO2MAX, 1.0),
    "score": UnitDef(Dimension.SCORE, 1.0),
}

#: Accepted aliases from source formats, mapped to registry units.
ALIASES: dict[str, str] = {
    "meter": "m",
    "meters": "m",
    "metre": "m",
    "metres": "m",
    "kilometer": "km",
    "kilometers": "km",
    "mile": "mi",
    "miles": "mi",
    "yard": "yd",
    "yards": "yd",
    "feet": "ft",
    "foot": "ft",
    "kph": "km/h",
    "kmh": "km/h",
    "kilogram": "kg",
    "kilograms": "kg",
    "kgs": "kg",
    "lbs": "lb",
    "pound": "lb",
    "pounds": "lb",
    "cal": "kcal",  # nutrition-label "Calories" are kilocalories
    "kilocalorie": "kcal",
    "kilocalories": "kcal",
    "kilojoule": "kJ",
    "kj": "kJ",
    "sec": "s",
    "seconds": "s",
    "minutes": "min",
    "hours": "h",
    "watts": "W",
    "watt": "W",
    "beats/min": "bpm",
    "celsius": "degC",
    "fahrenheit": "degF",
    "percent": "%",
    "brpm": "breaths/min",
    "ml": "mL",
    "l": "L",
    "steps": "count",
}


def resolve_unit(unit: str) -> str:
    """Return the registry unit for ``unit`` or its alias; raise UnitError if unknown."""
    if unit in UNITS:
        return unit
    alias = ALIASES.get(unit) or ALIASES.get(unit.strip().lower())
    if alias:
        return alias
    raise UnitError(details={"unit": unit[:32]})


def dimension_of(unit: str) -> Dimension:
    return UNITS[resolve_unit(unit)].dimension


def canonical_unit(dimension: Dimension) -> str:
    return CANONICAL_UNITS[dimension]


def convert(value: float, from_unit: str, to_unit: str) -> float:
    """Convert ``value`` between compatible units. Raises UnitError for incompatible units."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise UnitError("Value must be a finite number.")
    src, dst = UNITS[resolve_unit(from_unit)], UNITS[resolve_unit(to_unit)]
    if src.dimension is not dst.dimension:
        raise UnitError(details={"from": src.dimension.value, "to": dst.dimension.value})
    canonical = value * src.factor + src.offset
    return (canonical - dst.offset) / dst.factor


def to_canonical(value: float, unit: str) -> tuple[float, str]:
    dim = dimension_of(unit)
    target = CANONICAL_UNITS[dim]
    return convert(value, unit, target), target


#: Relative tolerance guaranteed for round trips through canonical units.
ROUND_TRIP_REL_TOLERANCE = 1e-9
