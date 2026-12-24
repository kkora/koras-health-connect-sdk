import pytest
from pydantic import BaseModel

from koras_health_connect.abstractions.contracts import RequestContext
from koras_health_connect.privacy.classification import (
    DEFAULT_CLASSIFIER,
    FieldClassifier,
    Sensitivity,
    field_paths,
    most_restrictive,
)

pytestmark = pytest.mark.feature("HC-SDK-073")


@pytest.mark.parametrize(
    ("path", "level"),
    [
        ("route[].latitude", Sensitivity.LOCATION),
        ("samples[].position_lat", Sensitivity.LOCATION),
        ("access_token", Sensitivity.SECRET),
        ("client_secret", Sensitivity.SECRET),
        ("scope.tenant_id", Sensitivity.IDENTITY),
        ("provenance.source_id", Sensitivity.OPERATIONAL),
        ("extensions[].value", Sensitivity.RESTRICTED_UNKNOWN),
        ("brand_new_field", Sensitivity.RESTRICTED_UNKNOWN),
    ],
)
def test_generic_classification(path, level):
    assert DEFAULT_CLASSIFIER.classify("activity", path) is level


def test_unknown_field_is_restrictive_and_explained():
    level, rule = DEFAULT_CLASSIFIER.explain("any", "mystery.value")
    assert level is Sensitivity.RESTRICTED_UNKNOWN and rule is None


def test_type_specific_rules_take_precedence_and_are_immutable():
    c = DEFAULT_CLASSIFIER.with_rules("wellness", [("value.*", Sensitivity.HEALTH)])
    assert c.classify("wellness", "value.canonical") is Sensitivity.HEALTH
    assert DEFAULT_CLASSIFIER.classify("wellness", "value.canonical") is Sensitivity.RESTRICTED_UNKNOWN


def test_most_restrictive_ordering():
    assert most_restrictive([Sensitivity.HEALTH, Sensitivity.LOCATION, Sensitivity.ORDINARY]) is Sensitivity.LOCATION
    assert most_restrictive([]) is Sensitivity.ORDINARY


def test_field_paths_descend_nested_models_and_sequences():
    class Point(BaseModel):
        latitude: float
        longitude: float

    class Rec(BaseModel):
        name: str
        route: tuple[Point, ...] = ()
        home: Point | None = None

    assert field_paths(Rec) == ["home.latitude", "home.longitude", "name", "route[].latitude", "route[].longitude"]
    classified = FieldClassifier().classify_model(Rec, "x")
    assert classified["route[].latitude"] is Sensitivity.LOCATION


def test_request_context_fields_all_classifiable():
    classified = DEFAULT_CLASSIFIER.classify_model(RequestContext, "context")
    assert classified["tenant_id"] is Sensitivity.IDENTITY
    assert classified["correlation_id"] is Sensitivity.OPERATIONAL


@pytest.mark.parametrize("path", ["extensions[].location", "extensions[].subject_id", "extensions[].name"])
def test_extension_paths_never_downgraded(path):
    assert DEFAULT_CLASSIFIER.classify("activity", path) is Sensitivity.RESTRICTED_UNKNOWN


def test_type_rule_cannot_downgrade_generic_match():
    c = DEFAULT_CLASSIFIER.with_rules("activity", [("route*", Sensitivity.ORDINARY)])
    assert c.classify("activity", "route[].latitude") is Sensitivity.LOCATION
