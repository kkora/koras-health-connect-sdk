import pytest

from koras_health_connect.abstractions.adapter import OpaqueCursor, ReadQuery
from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.core.errors import (
    ContractValidationError,
    RateLimitedError,
    ReauthorizationRequiredError,
    SourceUnavailableError,
    TransientError,
)
from koras_health_connect.normalization.quality import validate_record
from koras_health_connect.providers.synthetic import FaultPlan, SyntheticProviderAdapter
from tests.support.factories import ctx, synthetic_sdk

pytestmark = pytest.mark.feature("HC-SDK-088")
ALL = frozenset(DataCategory) - {DataCategory.NUTRITION, DataCategory.CONNECTION}


def drain(sdk, query):
    out, q = [], query
    while True:
        page = sdk.read_page(ctx(), q)
        out.extend(page.records)
        if page.complete:
            return out
        q = query.model_copy(update={"cursor": page.next_cursor})


def test_same_seed_reproducible_different_seed_differs():
    a = SyntheticProviderAdapter(seed=7).generate(ctx().scope, ALL)
    b = SyntheticProviderAdapter(seed=7).generate(ctx().scope, ALL)
    c = SyntheticProviderAdapter(seed=8).generate(ctx().scope, ALL)
    assert [r.to_json_dict() for r in a] == [r.to_json_dict() for r in b]
    assert [r.to_json_dict() for r in a] != [r.to_json_dict() for r in c]
    assert {r.record_type for r in a} == {"activity", "workout", "wellness", "sleep", "body"}


def test_pagination_covers_all_records_exactly_once():
    sdk, _, adapter, _ = synthetic_sdk(days=10)
    q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY, DataCategory.WELLNESS}), page_size=4)
    records = drain(sdk, q)
    ids = [r.record_id for r in records]
    assert len(ids) == len(set(ids)) == len(adapter.generate(ctx().scope, q.categories))


def test_generated_records_are_valid_and_synthetic():
    for r in SyntheticProviderAdapter(seed=1, days=7).generate(ctx().scope, ALL):
        assert validate_record(r).status.value in ("valid", "warning")
        assert r.provenance.source_id == "synthetic"


@pytest.mark.parametrize(
    ("faults", "exc"),
    [
        (FaultPlan(transient_on_pages=frozenset({0})), TransientError),
        (FaultPlan(rate_limited_on_pages=frozenset({0}), retry_after_seconds=7), RateLimitedError),
        (FaultPlan(unavailable_on_pages=frozenset({0})), SourceUnavailableError),
        (FaultPlan(reauth_on_page=0), ReauthorizationRequiredError),
        (FaultPlan(permanent_failure_on_page=0), SourceUnavailableError),
    ],
)
def test_injected_faults(faults, exc):
    sdk, *_ = synthetic_sdk(faults=faults)
    q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=2)
    with pytest.raises(exc) as ei:
        sdk.read_page(ctx(), q)
    if exc is RateLimitedError:
        assert ei.value.retry_after == 7


def test_transient_faults_clear_after_configured_failures():
    sdk, *_ = synthetic_sdk(faults=FaultPlan(transient_on_pages=frozenset({0}), failures_per_page=2))
    q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=2)
    for _ in range(2):
        with pytest.raises(TransientError):
            sdk.read_page(ctx(), q)
    assert sdk.read_page(ctx(), q).records


def test_malformed_injection_detected_by_quality():
    sdk, *_ = synthetic_sdk(faults=FaultPlan(malformed_on_pages=frozenset({0})))
    page = sdk.read_page(ctx(), ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=2))
    assert page.diagnostics[0].code == "SYNTHETIC_MALFORMED_INJECTED"
    assert validate_record(page.records[0]).status.value == "invalid"


def test_cursor_tampering_and_query_mismatch_rejected():
    sdk, *_ = synthetic_sdk()
    q = ReadQuery(categories=frozenset({DataCategory.ACTIVITY}), page_size=2)
    page = sdk.read_page(ctx(), q)
    other = ReadQuery(categories=frozenset({DataCategory.SLEEP}), page_size=2, cursor=page.next_cursor)
    with pytest.raises(ContractValidationError):
        sdk.read_page(ctx(), other)
    with pytest.raises(ContractValidationError):
        sdk.read_page(ctx(), q.model_copy(update={"cursor": OpaqueCursor(value="not-base64!!")}))


def test_no_external_endpoint_and_fabricated_locations_only():
    adapter = SyntheticProviderAdapter()
    assert not adapter.descriptor.requires_network
    routes = [p for r in adapter.generate(ctx().scope, ALL) if r.record_type == "workout" for p in r.route]
    assert routes and all(9.9 < p.latitude < 11 and -31 < p.longitude < -29 for p in routes)
