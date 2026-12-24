import pytest
from pydantic import ValidationError

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Operation, Purpose
from koras_health_connect.core.errors import ConfigurationError
from koras_health_connect.models.activity import ActivityRecord
from koras_health_connect.models.base import ProviderMetric
from koras_health_connect.models.values import measure
from koras_health_connect.normalization.provider_metrics import (
    ExtensionDefinition,
    ExtensionValueKind,
    default_extension_registry,
    preserve_extensions,
    source_vendor,
)
from koras_health_connect.privacy.engine import DenyReason
from koras_health_connect.privacy.source_policy import PolicyRegistry
from tests.support.factories import ctx, grant, make_engine
from tests.support.records import envelope

pytestmark = pytest.mark.feature("HC-SDK-070")


def synthetic_policy():
    return PolicyRegistry().get("synthetic")


def test_registered_allowed_extension_preserved_with_method_and_scale():
    m = ProviderMetric(namespace="synthetic.device_score", value=measure(72, "score"))
    result = preserve_extensions(
        [m], source_id="synthetic", policy=synthetic_policy(), registry=default_extension_registry()
    )
    kept = result.kept[0]
    assert kept.method == "synthetic-v1" and kept.scale.maximum == 100 and kept.value.original_value == 72
    rec = ActivityRecord(**envelope(extensions=result.kept))
    assert ActivityRecord.model_validate(rec.to_json_dict()) == rec


def test_unknown_foreign_disallowed_and_invalid_extensions_dropped():
    reg = default_extension_registry()
    reg.register(ExtensionDefinition(namespace="garmin.body_battery", value_kind=ExtensionValueKind.NUMERIC))
    reg.register(ExtensionDefinition(namespace="synthetic.unlisted", value_kind=ExtensionValueKind.TEXT))
    metrics = [
        ProviderMetric(namespace="vendor.unknown", text_value="x"),
        ProviderMetric(namespace="garmin.body_battery", value=measure(50, "score")),
        ProviderMetric(namespace="synthetic.unlisted", text_value="x"),
        ProviderMetric(namespace="synthetic.device_score", text_value="not numeric"),
    ]
    r = preserve_extensions(metrics, source_id="synthetic", policy=synthetic_policy(), registry=reg)
    assert r.kept == ()
    assert (r.dropped_unregistered, r.dropped_foreign_namespace, r.dropped_not_allowed, r.dropped_invalid) == (
        1,
        1,
        1,
        1,
    )


def test_registry_rejects_collisions_and_bad_units():
    reg = default_extension_registry()
    with pytest.raises(ConfigurationError):
        reg.register(ExtensionDefinition(namespace="synthetic.device_score", value_kind=ExtensionValueKind.TEXT))
    from koras_health_connect.core.errors import UnitError

    with pytest.raises(UnitError):
        reg.register(
            ExtensionDefinition(namespace="synthetic.weird", value_kind=ExtensionValueKind.NUMERIC, unit="parsec")
        )
    with pytest.raises(ValidationError):
        ExtensionDefinition(namespace="NoDot", value_kind=ExtensionValueKind.TEXT)


def test_extensions_denied_for_ai_and_file_sources_by_default():
    engine, *_ = make_engine(grant(), grant(source="file.csv", gid="g2"))
    ai = ctx(purpose=Purpose.AI_DISCLOSURE, destination=Destination.AI_ASSISTANT)
    d = engine.decide(ai, Operation.AI_DISCLOSE, [DataCategory.PROVIDER_EXTENSION])
    assert not d.allowed and DenyReason.AI_NOT_ALLOWED in d.reasons
    d2 = engine.decide(ctx(source="file.csv"), Operation.STORE, [DataCategory.PROVIDER_EXTENSION])
    assert not d2.allowed


def test_source_vendor_prefix():
    assert source_vendor("file.csv") == "csv" and source_vendor("garmin") == "garmin"


def test_extension_must_carry_exactly_the_declared_kind():
    both = ProviderMetric(namespace="synthetic.device_score", value=measure(5, "score"), text_value="smuggled")
    r = preserve_extensions(
        [both], source_id="synthetic", policy=synthetic_policy(), registry=default_extension_registry()
    )
    assert r.kept == () and r.dropped_invalid == 1
