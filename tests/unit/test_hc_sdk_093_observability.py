import pytest

from koras_health_connect.abstractions.contracts import OperationOutcome
from koras_health_connect.core.errors import PolicyDeniedError
from koras_health_connect.observability.telemetry import (
    ATTRIBUTES,
    EVENT_NAMES,
    InMemoryTelemetrySink,
    NullTelemetrySink,
    Telemetry,
    bytes_bucket,
)

pytestmark = pytest.mark.feature("HC-SDK-093")


def test_disabled_by_default_and_null_sink():
    t = Telemetry(InMemoryTelemetrySink())
    assert not t.enabled
    t.emit("sync.run", OperationOutcome.SUCCESS, records=3)
    NullTelemetrySink().emit(None)  # type: ignore[arg-type]


def test_structured_event_emitted_when_enabled():
    sink = InMemoryTelemetrySink()
    t = Telemetry(sink, enabled=True)
    t.emit(
        "import.file",
        OperationOutcome.SUCCESS,
        duration_ms=1.5,
        format="gpx",
        records=10,
        bytes_bucket=bytes_bucket(2048),
    )
    e = sink.events[0]
    assert e.name == "import.file" and e.attributes == {"format": "gpx", "records": 10, "bytes_bucket": "lt_1m"}


@pytest.mark.parametrize(
    "attrs",
    [
        {"tenant_id": "t1"},
        {"subject": "x"},
        {"format": "Has Space"},
        {"format": "a" * 40},
        {"records": -1},
        {"records": True},
        {"format": "51.507351, -0.127758"},
    ],
)
def test_identifiers_and_high_cardinality_rejected(attrs):
    t = Telemetry(InMemoryTelemetrySink(), enabled=True)
    with pytest.raises(ValueError):
        t.emit("sync.run", OperationOutcome.SUCCESS, **attrs)


def test_unknown_event_and_error_code_rejected():
    t = Telemetry(InMemoryTelemetrySink(), enabled=True)
    with pytest.raises(ValueError):
        t.emit("user.email_sent", OperationOutcome.SUCCESS)
    with pytest.raises(ValueError):
        t.emit("sync.run", OperationOutcome.FAILED, error_code="HC-NOPE")


def test_sink_failure_does_not_break_operation():
    class Boom:
        def emit(self, e):
            raise RuntimeError("down")

    t = Telemetry(Boom(), enabled=True)
    t.emit("sync.run", OperationOutcome.SUCCESS)
    assert t.dropped == 1


def test_span_records_outcomes_and_error_categories():
    sink = InMemoryTelemetrySink()
    t = Telemetry(sink, enabled=True)
    with t.span("sync.run", source_kind="synthetic") as extra:
        extra["records"] = 2
    with pytest.raises(PolicyDeniedError):
        with t.span("sync.run"):
            raise PolicyDeniedError()
    with pytest.raises(ZeroDivisionError):
        with t.span("sync.run"):
            raise ZeroDivisionError
    outcomes = [(e.outcome, e.error_code) for e in sink.events]
    assert outcomes == [
        (OperationOutcome.SUCCESS, None),
        (OperationOutcome.DENIED, "HC-POL-001"),
        (OperationOutcome.FAILED, "HC-SYS-001"),
    ]
    assert sink.events[0].attributes == {"source_kind": "synthetic", "records": 2}


def test_allowlists_contain_no_identifier_keys():
    for key in ATTRIBUTES:
        assert not any(w in key for w in ("tenant", "subject", "user", "account", "token", "lat", "lon", "email"))
    assert all("." in n for n in EVENT_NAMES)
