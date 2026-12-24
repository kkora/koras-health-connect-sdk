import pytest

from koras_health_connect.models import (
    ActivityRecord,
    MeasuredValue,
    SportType,
    StrengthSet,
    ValueStatus,
    WorkoutRecord,
    measure,
)
from koras_health_connect.models.workout import StrengthSetType
from tests.support.records import envelope
from tests.unit.metrics.w3_helpers import codes, status

pytestmark = pytest.mark.feature("HC-SDK-030")


def workout(sets):
    a = ActivityRecord(**envelope("a", sport=SportType.STRENGTH))
    return WorkoutRecord(**envelope("w"), activity_id=a.record_id, strength_sets=tuple(sets))


def test_sets_reps_and_load_retained_with_units():
    w = workout(
        [
            StrengthSet(
                index=0,
                exercise_name="Barbell back squat",
                set_type=StrengthSetType.ACTIVE,
                repetitions=5,
                load=measure(225, "lb"),
            ),
            StrengthSet(index=1, exercise_name="Push-up", repetitions=20),
        ]
    )
    assert round(w.strength_sets[0].load.value, 1) == 102.1 and w.strength_sets[0].load.original_unit == "lb"
    assert w.strength_sets[1].load.status is ValueStatus.MISSING  # bodyweight: no load fabricated
    assert status(w) == "valid"


def test_unknown_exercises_preserved_and_sparse_entries_allowed():
    w = workout([StrengthSet(index=0, exercise_name="vendor_exercise_4711"), StrengthSet(index=1)])
    assert w.strength_sets[0].exercise_name == "vendor_exercise_4711" and w.strength_sets[1].repetitions is None


def test_non_mass_load_flagged_and_no_recommendations():
    bad = workout([StrengthSet(index=0, load=MeasuredValue(value=5, unit="m"))])
    assert "STRENGTH_LOAD_NOT_MASS" in codes(bad)
    assert not any(n in StrengthSet.model_fields for n in ("recommended_load", "next_set", "one_rep_max_estimate"))
