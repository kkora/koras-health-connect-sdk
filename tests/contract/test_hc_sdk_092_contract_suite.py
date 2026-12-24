import pytest
from tests.support.records import envelope

from koras_health_connect.abstractions.adapter import (
    AdapterDescriptor,
    Capability,
    ProviderAdapter,
    SourceKind,
    SyncPage,
)
from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.models import ActivityRecord
from koras_health_connect.providers.synthetic import SyntheticProviderAdapter
from koras_health_connect.testing.contract import AdapterContractError, assert_conforms, run_contract_suite

pytestmark = pytest.mark.feature("HC-SDK-092")


def test_synthetic_adapter_passes_full_suite():
    report = assert_conforms(lambda: SyntheticProviderAdapter(days=5))
    assert report.passed and len(report.checks) >= 14
    assert {c.name for c in report.checks} >= {
        "deny.forged_binding",
        "pagination.terminates",
        "network.none_attempted",
        "cancellation.honored",
        "records.scope_and_provenance",
    }


class Bad(ProviderAdapter):
    def __init__(self, mode):
        self.mode = mode

    @property
    def descriptor(self):
        return AdapterDescriptor(
            adapter_id="bad.adapter",
            source_id="bad_src",
            source_kind=SourceKind.PROVIDER,
            adapter_version="1",
            capabilities=(Capability(category=DataCategory.ACTIVITY),),
            contract_version="9.0" if self.mode == "version" else "1.0",
        )

    def __repr__(self):
        return "Bad(token=supersecretvalue123)" if self.mode == "repr" else "Bad()"

    def _read_page(self, request, cancel):
        if self.mode == "network":
            import socket

            socket.create_connection(("example.com", 443), timeout=0.1)
        if self.mode == "endless":
            from koras_health_connect.abstractions.adapter import OpaqueCursor

            return SyncPage(records=(), complete=False, next_cursor=OpaqueCursor(value="again"))
        if self.mode == "foreign":
            return SyncPage(records=(ActivityRecord(**envelope(source="synthetic")),), complete=True)
        return SyncPage(records=(), complete=True)


@pytest.mark.parametrize(
    ("mode", "failed"),
    [
        ("network", "network.none_attempted"),
        ("endless", "pagination.terminates"),
        ("version", "descriptor.contract_compatible"),
        ("repr", "repr.no_secrets"),
        ("foreign", "pagination.terminates"),
    ],
)
def test_nonconformant_adapters_fail(mode, failed):
    report = run_contract_suite(lambda: Bad(mode), max_pages=20)
    assert not report.passed
    assert failed in {c.name for c in report.failures()}
    with pytest.raises(AdapterContractError):
        assert_conforms(lambda: Bad(mode))


def test_invalid_factory_reported():
    def broken():
        raise RuntimeError("boom")

    report = run_contract_suite(broken)
    assert not report.passed and report.adapter_id == "<invalid>"
