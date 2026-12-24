import pytest

from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.connections.manager import CapabilityResolver, CapabilityStatus
from tests.support.factories import ctx
from tests.unit.connections.cloud import cloud_env

pytestmark = pytest.mark.feature("HC-SDK-023")


def test_capabilities_from_explicit_configuration_only():
    e = cloud_env()
    r = CapabilityResolver(e["sdk"]).resolve(
        e["ctx"], frozenset({DataCategory.ACTIVITY, DataCategory.SLEEP, DataCategory.NUTRITION})
    )
    assert r.categories[DataCategory.ACTIVITY] is CapabilityStatus.AVAILABLE
    assert r.categories[DataCategory.SLEEP] is CapabilityStatus.UNSUPPORTED  # adapter does not declare it
    assert e["transport"].requests == []  # no live discovery


def test_unknown_or_disabled_sources_unavailable_and_revoked_grants_denied():
    e = cloud_env()
    res = CapabilityResolver(e["sdk"])
    assert set(res.resolve(ctx(source="garmin")).categories.values()) == {CapabilityStatus.UNKNOWN}
    e["sdk"].revocation.revoke("tenant-a", "subject-1", "g-cloud")
    assert (
        res.resolve(e["ctx"], frozenset({DataCategory.ACTIVITY})).categories[DataCategory.ACTIVITY]
        is CapabilityStatus.DENIED
    )


def test_capabilities_scoped_per_connection_scopes():
    e = cloud_env()
    r = CapabilityResolver(e["sdk"]).resolve(
        e["ctx"],
        frozenset({DataCategory.ACTIVITY}),
        granted_scopes=frozenset(),
        scope_by_category={DataCategory.ACTIVITY: "activity.read"},
    )
    assert r.categories[DataCategory.ACTIVITY] is CapabilityStatus.DENIED
