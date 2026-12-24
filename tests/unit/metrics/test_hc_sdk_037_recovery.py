import json

import pytest

from koras_health_connect.abstractions.contracts import DataCategory, Destination, Purpose
from koras_health_connect.models import ScoreScale, ValueStatus
from koras_health_connect.normalization.metrics import comparable
from koras_health_connect.privacy.ai_disclosure import AIDisclosureGate
from koras_health_connect.privacy.source_policy import PolicyRegistry
from tests.support.factories import ctx, grant, make_engine
from tests.unit.metrics.w3_helpers import SCALE_5, SCALE_100, codes, obs, status

pytestmark = pytest.mark.feature("HC-SDK-037")


def test_scores_keep_scale_and_are_never_equated():
    a = obs("recovery_score", 82, "score", scale=SCALE_100, method="vendor-a")
    b = obs("readiness_score", 4, "score", rid="b", scale=SCALE_5, method="vendor-b")
    assert status(a) == "valid" and not comparable(a, b)
    assert not comparable(a, obs("recovery_score", 4, "score", rid="c", scale=SCALE_5, method="vendor-a"))
    assert not any(n in ("universal_score", "normalized_score") for n in type(a).model_fields)


def test_missing_value_metadata_and_out_of_scale():
    assert obs("recovery_score", scale=SCALE_100).value.status is ValueStatus.MISSING
    assert "SCORE_WITHOUT_SCALE" in codes(obs("readiness_score", 70, "score"))
    assert "OUTSIDE_SOURCE_SCALE" in codes(obs("recovery_score", 140, "score", scale=SCALE_100))
    with pytest.raises(ValueError):
        ScoreScale(minimum=5, maximum=1)


def test_policy_filtered_output():
    reg = PolicyRegistry()
    reg.restrict("synthetic", ai_disclosure_categories={DataCategory.ACTIVITY})
    engine, *_ = make_engine(grant(), registry=reg)
    d = AIDisclosureGate(engine).evaluate(
        ctx(purpose=Purpose.AI_DISCLOSURE, destination=Destination.AI_ASSISTANT),
        [obs("recovery_score", 82, "score", scale=SCALE_100)],
    )
    assert not d.allowed and "82" not in json.dumps(d.payload)
