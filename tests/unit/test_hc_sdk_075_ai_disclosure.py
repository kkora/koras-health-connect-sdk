import json

import pytest
from tests.support.factories import ctx, grant, make_engine
from tests.support.records import SCOPE, envelope, instant

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose
from koras_health_connect.core.errors import ScopeViolationError
from koras_health_connect.models.activity import ActivityRecord
from koras_health_connect.models.base import ProviderMetric
from koras_health_connect.models.values import measure
from koras_health_connect.models.workout import Sample, TrackPoint, WorkoutRecord
from koras_health_connect.privacy.ai_disclosure import AIDisclosureGate
from koras_health_connect.privacy.source_policy import PolicyRegistry

pytestmark = pytest.mark.feature("HC-SDK-075")

AI = {"purpose": Purpose.AI_DISCLOSURE, "destination": Destination.AI_ASSISTANT}


def records():
    a = ActivityRecord(
        **envelope(
            "a",
            distance=measure(10, "km"),
            avg_heart_rate=measure(150, "bpm"),
            extensions=(ProviderMetric(namespace="synthetic.effort_label", text_value="hard"),),
        )
    )
    w = WorkoutRecord(
        **envelope("w"),
        activity_id=a.record_id,
        route=(TrackPoint(latitude=12.345678, longitude=1.5),),
        samples=(Sample(time=instant(), heart_rate=150.0),),
    )
    return [a, w]


def test_allowed_with_consent_but_location_and_extensions_withheld():
    engine, *_ = make_engine(grant())
    d = AIDisclosureGate(engine).evaluate(ctx(**AI), records())
    assert d.allowed and d.records_disclosed == 2
    blob = json.dumps(d.payload)
    assert "12.345678" not in blob and "effort_label" not in blob
    assert "tenant-a" not in blob and "subject-1" not in blob and "record_id" not in blob
    assert d.payload[0]["provenance"] == {"source_id": "synthetic"}
    assert {"location", "provider_extension"} <= set(
        d.per_record[1].withheld_categories + d.per_record[0].withheld_categories
    )


def test_denied_without_ai_purpose_in_consent():
    engine, *_ = make_engine(grant(purposes=[Purpose.SYNC]))
    d = AIDisclosureGate(engine).evaluate(ctx(**AI), records())
    assert not d.allowed and d.payload == ()


def test_denied_for_prohibited_and_file_sources():
    engine, *_ = make_engine(grant(source="file.gpx"), grant(source="strava", gid="g2"))
    for source in ("file.gpx", "strava"):
        recs = [ActivityRecord(**envelope("x", source=source))]
        d = AIDisclosureGate(engine).evaluate(ctx(source=source, **AI), recs)
        assert not d.allowed and d.records_disclosed == 0


def test_revoked_consent_denies():
    engine, store, clock = make_engine(grant())
    gate = AIDisclosureGate(engine)
    assert gate.evaluate(ctx(**AI), records()).allowed
    store.revoke("tenant-a", "subject-1", "g1", clock.now())
    assert not gate.evaluate(ctx(**AI), records()).allowed


def test_destination_mismatch_and_non_ai_context_denied():
    engine, *_ = make_engine(grant())
    d = AIDisclosureGate(engine).evaluate(
        ctx(purpose=Purpose.AI_DISCLOSURE, destination=Destination.USER_DISPLAY), records()
    )
    assert not d.allowed and d.reasons == ("context_not_ai_disclosure",)


def test_field_filtering_and_category_policy_narrowing():
    reg = PolicyRegistry()
    reg.restrict("synthetic", ai_disclosure_categories={DataCategory.ACTIVITY})
    engine, *_ = make_engine(grant(), registry=reg)
    d = AIDisclosureGate(engine).evaluate(ctx(**AI), records(), include_paths=["distance", "sport", "avg_heart_rate"])
    act = d.payload[0]
    assert set(act) <= {"distance", "sport", "avg_heart_rate"} and "avg_heart_rate" not in act
    assert d.per_record[1].disclosed is False  # workout category not authorized for AI


def test_cross_scope_records_rejected_and_source_mismatch_excluded():
    engine, *_ = make_engine(grant())
    other = ActivityRecord(**envelope("o", scope=SCOPE.model_copy(update={"tenant_id": "tenant-b"})))
    with pytest.raises(ScopeViolationError):
        AIDisclosureGate(engine).evaluate(ctx(**AI), [other])
    gpx = ActivityRecord(**envelope("g", source="file.gpx"))
    d = AIDisclosureGate(engine).evaluate(ctx(**AI), [gpx])
    assert d.per_record[0].reasons == ("source_mismatch",)


def test_explicit_location_authorization_allows_route():
    reg = PolicyRegistry()
    base = reg.get("synthetic")
    from koras_health_connect.privacy.source_policy import PolicyRegistry as PR

    custom = base.validated_copy(
        ai_disclosure_categories=base.ai_disclosure_categories | {DataCategory.LOCATION},
        ai_location_allowed=True,
        policy_version="custom",
    )
    engine, *_ = make_engine(grant(), registry=PR([custom]))
    d = AIDisclosureGate(engine).evaluate(ctx(**AI), records())
    assert "12.345678" in json.dumps(d.payload)


def test_link_ids_quality_issues_and_unlisted_extensions_never_disclosed():
    from tests.support.records import interval

    from koras_health_connect.models.base import QualityIssue, QualityReport, QualitySeverity
    from koras_health_connect.models.workout import Lap

    reg = PolicyRegistry()
    base = reg.get("synthetic")
    custom = base.validated_copy(
        ai_extensions_allowed=True,
        ai_disclosure_categories=base.ai_disclosure_categories | {DataCategory.PROVIDER_EXTENSION},
        policy_version="ext-ai",
    )
    engine, *_ = make_engine(grant(), registry=PolicyRegistry([custom]))
    a = ActivityRecord(**envelope("a"))
    q = QualityReport(
        status="warning",
        issues=(QualityIssue(code="OUT_OF_RANGE", path="samples[0].heart_rate", severity=QualitySeverity.WARNING),),
    )
    w = WorkoutRecord(
        **envelope("w"),
        activity_id=a.record_id,
        quality=q,
        laps=(Lap(index=0, source_lap_id="vendor-lap-9", interval=interval()),),
        extensions=(
            ProviderMetric(namespace="synthetic.effort_label", text_value="ok"),
            ProviderMetric(namespace="synthetic.unlisted_score", text_value="secret-ext"),
        ),
    )
    d = AIDisclosureGate(engine).evaluate(ctx(**AI), [w])
    blob = json.dumps(d.payload)
    assert a.record_id not in blob and "vendor-lap-9" not in blob
    assert "heart_rate" not in blob and d.payload[0]["quality"] == {"status": "warning"}
    assert "effort_label" in blob and "secret-ext" not in blob


def test_include_paths_also_limit_extensions():
    reg = PolicyRegistry()
    base = reg.get("synthetic")
    custom = base.validated_copy(
        ai_extensions_allowed=True,
        ai_disclosure_categories=base.ai_disclosure_categories | {DataCategory.PROVIDER_EXTENSION},
        policy_version="ext-ai",
    )
    engine, *_ = make_engine(grant(), registry=PolicyRegistry([custom]))
    d = AIDisclosureGate(engine).evaluate(ctx(**AI), records()[:1], include_paths=["distance"])
    assert "extensions" not in d.payload[0]
    d2 = AIDisclosureGate(engine).evaluate(ctx(**AI), records()[:1], include_paths=["distance", "extensions"])
    assert "extensions" in d2.payload[0]


def test_narrow_extension_paths_fail_closed():
    reg = PolicyRegistry()
    base = reg.get("synthetic")
    custom = base.validated_copy(
        ai_extensions_allowed=True,
        ai_disclosure_categories=base.ai_disclosure_categories | {DataCategory.PROVIDER_EXTENSION},
        policy_version="ext-ai",
    )
    engine, *_ = make_engine(grant(), registry=PolicyRegistry([custom]))
    d = AIDisclosureGate(engine).evaluate(ctx(**AI), records()[:1], include_paths=["extensions[].namespace"])
    assert "extensions" not in d.payload[0]
