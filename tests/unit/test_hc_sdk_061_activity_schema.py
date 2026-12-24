import json

import pytest
from pydantic import ValidationError
from tests.support.records import envelope

from koras_health_connect.models.activity import ActivityRecord, SportType
from koras_health_connect.models.base import ProviderMetric, classifier_for
from koras_health_connect.models.values import MeasuredValue, ValueStatus, measure
from koras_health_connect.privacy.classification import field_paths

pytestmark = pytest.mark.feature("HC-SDK-061")


def test_minimal_activity_defaults_unknown_and_missing():
    a = ActivityRecord(**envelope())
    assert a.sport is SportType.UNKNOWN and a.distance.status is ValueStatus.MISSING
    assert a.schema_version == "1.0.0" and a.record_type == "activity"


def test_serialization_round_trip():
    a = ActivityRecord(
        **envelope(
            sport=SportType.RUNNING,
            source_sport="trail_run",
            distance=measure(10, "km"),
            elapsed_time=measure(3600, "s"),
            extensions=(ProviderMetric(namespace="vendor.effort", text_value="hard"),),
        )
    )
    data = json.loads(json.dumps(a.to_json_dict()))
    assert ActivityRecord.model_validate(data) == a


@pytest.mark.parametrize("drop", ["record_id", "scope", "provenance", "interval"])
def test_missing_identity_rejected(drop):
    data = envelope()
    data.pop(drop)
    with pytest.raises(ValidationError):
        ActivityRecord(**data)


def test_invalid_record_id_and_negative_duration_rejected():
    with pytest.raises(ValidationError):
        ActivityRecord(**envelope(record_id="not-a-uuid"))
    with pytest.raises(ValidationError):
        ActivityRecord(**envelope(elapsed_time=MeasuredValue(value=-1, unit="s")))


def test_relationship_and_swim_constraints():
    parent = ActivityRecord(**envelope("p"))
    with pytest.raises(ValidationError):
        ActivityRecord(**envelope("leg", leg_index=0))
    leg = ActivityRecord(**envelope("leg", parent_activity_id=parent.record_id, leg_index=0))
    assert leg.parent_activity_id == parent.record_id
    with pytest.raises(ValidationError):
        ActivityRecord(**envelope("x", sport=SportType.RUNNING, pool_length=measure(25, "m")))


def test_duplicate_extension_namespace_rejected():
    ext = ProviderMetric(namespace="vendor.effort", text_value="x")
    with pytest.raises(ValidationError):
        ActivityRecord(**envelope(extensions=(ext, ext)))


def test_sport_enum_extensible_with_explicit_unknown():
    assert {"unknown", "other"} <= {s.value for s in SportType}


def test_every_field_explicitly_classified():
    c = classifier_for(ActivityRecord)
    unmatched = [p for p in field_paths(ActivityRecord) if c.explain("activity", p)[1] is None]
    assert unmatched == []
