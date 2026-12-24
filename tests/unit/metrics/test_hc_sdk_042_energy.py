import math

import pytest

from koras_health_connect.file_import import import_file
from koras_health_connect.file_import.tabular import ColumnMapping, ColumnSpec
from koras_health_connect.models import (
    ActivityRecord,
    Aggregation,
    MeasuredValue,
    ObservationKind,
    ValueStatus,
    WellnessMetric,
    WellnessObservation,
    measure,
)
from koras_health_connect.normalization.metrics import energy_breakdown
from koras_health_connect.normalization.quality import validate_record
from tests.support.factories import ctx
from tests.support.records import envelope

pytestmark = pytest.mark.feature("HC-SDK-042")


def test_active_and_total_not_conflated_and_kj_converted():
    m = ColumnMapping(
        record_type="activity",
        start_column="s",
        fields={
            "active_energy": ColumnSpec(column="active_kj", unit="kJ"),
            "total_energy": ColumnSpec(column="total_kcal", unit="kcal"),
        },
    )
    (a,) = import_file(
        ctx(source="file.csv"), data=b"s,active_kj,total_kcal\n2026-03-01T07:00:00Z,1046,\n", mapping=m
    ).records
    b = energy_breakdown(a)
    assert math.isclose(b.active.value, 250.0, rel_tol=1e-3) and b.active.original_unit == "kJ"
    assert b.total.status is ValueStatus.MISSING and b.basis == "session"


def test_active_exceeding_total_flagged_and_no_prescription_fields():
    a = ActivityRecord(**envelope(active_energy=measure(900, "kcal"), total_energy=measure(500, "kcal")))
    assert "ACTIVE_EXCEEDS_TOTAL_ENERGY" in {i.code for i in validate_record(a).issues}
    assert not any("target" in f or "goal" in f for f in ActivityRecord.model_fields)


def test_daily_energy_observations_canonical_and_aggregate():
    good = WellnessObservation(
        **envelope(),
        metric=WellnessMetric.TOTAL_ENERGY,
        kind=ObservationKind.AGGREGATE,
        aggregation=Aggregation.SUM,
        value=measure(10460, "kJ"),
    )
    assert good.value.unit == "kcal" and round(good.value.value) == 2500
    assert validate_record(good).status.value == "valid"
    bad = WellnessObservation(
        **envelope("x"),
        metric=WellnessMetric.ACTIVE_ENERGY,
        kind=ObservationKind.SAMPLE,
        value=MeasuredValue(value=5, unit="kJ"),
    )
    codes = {i.code for i in validate_record(bad).issues}
    assert {"ENERGY_UNIT_NOT_CANONICAL", "ENERGY_SHOULD_BE_AGGREGATE"} <= codes


def test_missing_energy_is_missing():
    assert energy_breakdown(ActivityRecord(**envelope())).active.status is ValueStatus.MISSING
