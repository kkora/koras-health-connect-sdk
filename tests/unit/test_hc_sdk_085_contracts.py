import json

import pytest
from pydantic import ValidationError

from koras_health_connect.abstractions.contracts import (
    SCHEMA_VERSION,
    ContractModel,
    DataCategory,
    Destination,
    ExtensionPolicy,
    Purpose,
    RecordScope,
    RequestContext,
)

pytestmark = pytest.mark.feature("HC-SDK-085")


def ctx(**kw):
    base = dict(
        tenant_id="t1",
        subject_id="s1",
        source_id="synthetic",
        purpose=Purpose.SYNC,
        destination=Destination.CONSUMER_STORAGE,
    )
    base.update(kw)
    return RequestContext(**base)


def test_context_round_trip_json():
    c = ctx(connection_id="c-1")
    data = json.loads(json.dumps(c.to_json_dict()))
    assert RequestContext.from_json_dict(data) == c
    assert data["purpose"] == "sync"


def test_contracts_are_frozen_and_reject_unknown_fields():
    c = ctx()
    with pytest.raises(ValidationError):
        c.tenant_id = "other"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        RequestContext.model_validate({**c.to_json_dict(), "extra": 1})


@pytest.mark.parametrize("bad", ["", " t", "t/1", "../x", "a" * 129, "t 1"])
def test_scoped_ids_reject_unsafe_values(bad):
    with pytest.raises(ValidationError):
        ctx(tenant_id=bad)


def test_source_id_lowercase_constraint():
    with pytest.raises(ValidationError):
        ctx(source_id="Synthetic")


def test_correlation_ids_unique_and_scope_property():
    a, b = ctx(), ctx()
    assert a.correlation_id != b.correlation_id
    assert a.scope == RecordScope(tenant_id="t1", subject_id="s1")


def test_for_purpose_keeps_identity():
    c = ctx().for_purpose(Purpose.AI_DISCLOSURE, Destination.AI_ASSISTANT)
    assert (c.tenant_id, c.subject_id, c.purpose) == ("t1", "s1", Purpose.AI_DISCLOSURE)


def test_schema_version_semver_and_evolution_rules_documented():
    major, minor, patch = (int(x) for x in SCHEMA_VERSION.split("."))
    assert major >= 1
    assert len(ExtensionPolicy.RULES) >= 3


def test_enums_are_string_valued_for_portable_serialization():
    for enum in (Purpose, Destination, DataCategory):
        for member in enum:
            assert isinstance(member.value, str) and member.value == member.value.lower()


def test_json_schema_generation_for_contracts():
    schema = RequestContext.model_json_schema()
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) >= {"tenant_id", "subject_id", "source_id", "purpose", "destination"}
    assert issubclass(RecordScope, ContractModel)
