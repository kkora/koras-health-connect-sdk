import pytest

from koras_health_connect.models import ActivityRecord, SportType, measure
from koras_health_connect.normalization.metrics import multisport_issues
from tests.support.records import envelope, interval

pytestmark = pytest.mark.feature("HC-SDK-031")


def tri(legs_spec, parent_end=7200):
    parent = ActivityRecord(
        **envelope("p", sport=SportType.MULTISPORT, interval=interval(0, parent_end), distance=measure(51.5, "km"))
    )
    legs = [
        ActivityRecord(
            **envelope(
                f"leg{i}",
                sport=s,
                interval=interval(a, b),
                parent_activity_id=parent.record_id,
                leg_index=i,
                distance=measure(d, "km"),
            )
        )
        for i, (s, a, b, d) in enumerate(legs_spec)
    ]
    return parent, legs


OK = [
    (SportType.SWIMMING, 0, 1500, 1.5),
    (SportType.TRANSITION, 1500, 1620, 0),
    (SportType.CYCLING, 1620, 5000, 40),
    (SportType.TRANSITION, 5000, 5100, 0),
    (SportType.RUNNING, 5100, 7100, 10),
]


def test_valid_triathlon_with_transitions_and_parent_total_unchanged():
    parent, legs = tri(OK)
    assert multisport_issues(parent, legs) == []
    assert parent.distance.value == 51500  # the parent total is the source value, never a sum of legs


def test_missing_leg_overlap_and_outside_session_flagged():
    parent, legs = tri(OK)
    assert "LEG_INDEX_GAP" in {i.code for i in multisport_issues(parent, legs[:2] + legs[3:])}
    parent, legs = tri([(SportType.SWIMMING, 0, 2000, 1.5), (SportType.CYCLING, 1500, 5000, 40)])
    assert "LEG_OVERLAP" in {i.code for i in multisport_issues(parent, legs)}
    parent, legs = tri(OK, parent_end=6000)
    assert "LEG_OUTSIDE_SESSION" in {i.code for i in multisport_issues(parent, legs)}


def test_nested_ids_must_reference_parent():
    parent, legs = tri(OK)
    stray = legs[0].validated_copy(parent_activity_id=ActivityRecord(**envelope("zz")).record_id)
    assert "LEG_PARENT_MISMATCH" in {i.code for i in multisport_issues(parent, [stray, *legs[1:]])}
    assert "PARENT_NOT_MULTISPORT" in {i.code for i in multisport_issues(legs[0], legs[1:])}
