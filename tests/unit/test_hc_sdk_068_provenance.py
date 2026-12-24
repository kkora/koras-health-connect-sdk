from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from koras_health_connect.core.errors import IntegrityError, LimitExceededError
from koras_health_connect.models.provenance import Provenance, TransformationStep, content_digest, file_fingerprint

pytestmark = pytest.mark.feature("HC-SDK-068")


def prov(**kw):
    base = dict(
        source_id="synthetic",
        source_namespace="synthetic",
        source_record_id="r-1",
        adapter_id="synthetic",
        adapter_version="1.0",
        sdk_version="0.1.0",
        ingested_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    base.update(kw)
    return Provenance(**base)


def test_round_trip_and_required_fields():
    p = prov(record_locator="session[0]", file_fingerprint=file_fingerprint(b"abc"))
    assert Provenance.model_validate(p.to_json_dict()) == p
    for missing in ("source_id", "source_record_id", "adapter_id"):
        data = p.to_json_dict()
        data.pop(missing)
        with pytest.raises(ValidationError):
            Provenance.model_validate(data)


def test_lineage_appends_without_changing_origin():
    p = prov()
    step = TransformationStep(step="normalize.units", component="units", component_version="1")
    q = p.with_step(step)
    assert q.lineage == (step,) and p.lineage == () and q.source_record_id == p.source_record_id
    with pytest.raises(ValidationError):
        q.source_id = "other"  # type: ignore[misc]


def test_decision_binding_cannot_be_overwritten():
    p = prov().with_decision(consent_grant_id="g1", policy_version="v1", decision_id="d1")
    assert p.with_decision(consent_grant_id="g1", policy_version="v1", decision_id="d1").decision_id == "d1"
    for g, v, d in [("g2", "v1", "d1"), ("g1", "v2", "d1"), ("g1", "v1", "d2"), (None, "v1", "d1")]:
        with pytest.raises(IntegrityError):
            p.with_decision(consent_grant_id=g, policy_version=v, decision_id=d)


def test_tamper_detection_via_digest():
    p = prov()
    digest = content_digest(p.to_json_dict())
    tampered = p.model_copy(update={"source_record_id": "r-2"})
    assert content_digest(tampered.to_json_dict()) != digest
    assert content_digest(p.to_json_dict()) == digest


def test_rejects_naive_time_and_bad_fingerprint():
    with pytest.raises(ValidationError):
        prov(ingested_at=datetime(2026, 1, 1))
    with pytest.raises(ValidationError):
        prov(file_fingerprint="md5:abc")


def test_no_raw_payload_field():
    assert not any("raw" in name or "payload" in name for name in Provenance.model_fields)


def test_lineage_limit_and_copies_are_validated():
    p = prov()
    step = TransformationStep(step="s", component="c", component_version="1")
    for _ in range(64):
        p = p.with_step(step)
    with pytest.raises(LimitExceededError):
        p.with_step(step)
    with pytest.raises(ValidationError):
        prov().validated_copy(source_record_id="")
