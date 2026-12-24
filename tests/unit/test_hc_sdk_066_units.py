import math

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from koras_health_connect.core.errors import UnitError
from koras_health_connect.models.values import MeasuredValue, ValueStatus, measure
from koras_health_connect.normalization.units import (
    CANONICAL_UNITS,
    ROUND_TRIP_REL_TOLERANCE,
    UNITS,
    Dimension,
    convert,
    resolve_unit,
    to_canonical,
)

pytestmark = pytest.mark.feature("HC-SDK-066")


@pytest.mark.parametrize(
    ("v", "f", "t", "expected"),
    [
        (1, "mi", "m", 1609.344),
        (10, "km", "mi", 6.213711922373339),
        (100, "kg", "lb", 220.46226218487757),
        (1, "kcal", "kJ", 4.184),
        (36, "km/h", "m/s", 10.0),
        (212, "degF", "degC", 100.0),
        (25, "yd", "m", 22.86),
        (1, "L", "mL", 1000),
    ],
)
def test_known_conversions(v, f, t, expected):
    assert math.isclose(convert(v, f, t), expected, rel_tol=1e-12)


@pytest.mark.parametrize(("f", "t"), [("m", "kg"), ("kcal", "W"), ("kg", "g"), ("bpm", "rpm"), ("rpm", "spm")])
def test_incompatible_units_rejected(f, t):
    with pytest.raises(UnitError):
        convert(1.0, f, t)


@pytest.mark.parametrize("bad", ["furlong", "", "MPH!"])
def test_unknown_units_rejected(bad):
    with pytest.raises(UnitError):
        resolve_unit(bad)


@pytest.mark.parametrize("v", [math.nan, math.inf, True, "1"])
def test_non_finite_values_rejected(v):
    with pytest.raises(UnitError):
        convert(v, "m", "km")


def test_aliases_and_every_dimension_has_canonical_unit():
    assert resolve_unit("Miles") == "mi" and resolve_unit("lbs") == "lb"
    for unit in UNITS.values():
        assert unit.dimension in CANONICAL_UNITS
    assert set(CANONICAL_UNITS) == set(Dimension)


@given(
    value=st.floats(min_value=-1e9, max_value=1e9, allow_nan=False, allow_infinity=False),
    unit=st.sampled_from(sorted(UNITS)),
)
def test_round_trip_within_tolerance(value, unit):
    canonical, cunit = to_canonical(value, unit)
    back = convert(canonical, cunit, unit)
    assert math.isclose(back, value, rel_tol=ROUND_TRIP_REL_TOLERANCE, abs_tol=1e-6)


def test_measure_keeps_original_and_missing_is_not_zero():
    mv = measure(5.0, "mi")
    assert mv.unit == "m" and mv.original_value == 5.0 and mv.original_unit == "mi"
    assert math.isclose(mv.value, 8046.72)
    missing = measure(None, "mi")
    assert missing.status is ValueStatus.MISSING and missing.value is None
    zero = measure(0.0, "m")
    assert zero.is_present and zero.value == 0.0


def test_measured_value_state_consistency():
    with pytest.raises(ValidationError):
        MeasuredValue(status=ValueStatus.PRESENT)
    with pytest.raises(ValidationError):
        MeasuredValue(status=ValueStatus.MISSING, value=0.0)
    with pytest.raises(ValidationError):
        MeasuredValue(value=math.inf, unit="m")
    inv = MeasuredValue.invalid(math.nan, "bpm")
    assert inv.original_value is None and inv.status is ValueStatus.INVALID
