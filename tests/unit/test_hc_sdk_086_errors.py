import asyncio

import pytest
from pydantic import BaseModel

from koras_health_connect.core import errors as E
from koras_health_connect.core.redaction import contains_sensitive_pattern, redact_text

pytestmark = pytest.mark.feature("HC-SDK-086")


def test_every_code_is_unique_and_categorized():
    assert len(E.ERROR_CODES) == len(set(E.ERROR_CODES))
    for code, (cat, retryable, msg) in E.ERROR_CODES.items():
        assert code.startswith("HC-") and isinstance(cat, E.ErrorCategory) and isinstance(retryable, bool) and msg


@pytest.mark.parametrize(
    ("cls", "category", "retryable"),
    [
        (E.ContractValidationError, "validation", False),
        (E.AuthorizationError, "authorization", False),
        (E.PolicyDeniedError, "policy", False),
        (E.TransportError, "transport", True),
        (E.TransientError, "transient", True),
        (E.RateLimitedError, "rate_limit", True),
        (E.SourceUnavailableError, "unavailable", True),
        (E.OperationCancelledError, "cancelled", False),
    ],
)
def test_categories_deterministic(cls, category, retryable):
    err = cls()
    assert err.category.value == category and err.retryable is retryable


def test_unknown_code_rejected():
    with pytest.raises(ValueError):
        E.HealthConnectError(code="HC-NOPE-999")


def test_safe_message_redacts_secrets_and_cause_hidden():
    try:
        try:
            raise RuntimeError("upstream said access_token=abc123secretvalue user bob@example.com")
        except RuntimeError as inner:
            raise E.TransportError("call failed with Bearer abcdefghijklmnop") from inner
    except E.TransportError as err:
        rendered = str(err) + repr(err) + str(err.to_dict())
        assert "abcdefghijklmnop" not in rendered
        assert "abc123secretvalue" not in rendered and "bob@example.com" not in rendered
        assert isinstance(err.__cause__, RuntimeError)


def test_rate_limit_retry_after_exposed():
    err = E.RateLimitedError(retry_after=12.5)
    assert err.to_dict()["retry_after"] == 12.5


def test_translate_pydantic_error_reports_fields_not_values():
    class M(BaseModel):
        heart_rate: int

    try:
        M(heart_rate="secret-health-value")  # type: ignore[arg-type]
    except Exception as exc:
        err = E.translate_exception(exc)
    assert err.code == "HC-VAL-001"
    assert "secret-health-value" not in str(err.to_dict())
    assert err.details["fields"] == "heart_rate"


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (asyncio.CancelledError(), "HC-CAN-001"),
        (TimeoutError("slow host 10.0.0.1"), "HC-TMP-001"),
        (ConnectionResetError("reset"), "HC-TRN-002"),
        (ZeroDivisionError("token=abc"), "HC-SYS-001"),
    ],
)
def test_exception_translation(exc, code):
    err = E.translate_exception(exc, correlation_id="corr-1234")
    assert err.code == code and err.correlation_id == "corr-1234"
    assert "token=abc" not in str(err)


def test_sdk_errors_pass_through_translation():
    err = E.PolicyDeniedError()
    assert E.translate_exception(err) is err


def test_details_drop_non_scalar_values():
    err = E.ContractValidationError(details={"ok": 1, "bad": {"nested": "x"}})  # type: ignore[dict-item]
    assert err.details == {"ok": 1}


def test_redaction_patterns():
    sample = "Bearer abcdefghijkl password=hunter2 eyJhbGciOi.eyJzdWIiOiIx.c2lnbmF0dXJl 51.50735, -0.12776"
    out = redact_text(sample)
    for secret in ("abcdefghijkl", "hunter2", "eyJzdWIiOiIx", "51.50735", "-0.12776"):
        assert secret not in out
    assert contains_sensitive_pattern(sample)
    assert len(redact_text("x" * 2000)) == 512


@pytest.mark.parametrize(
    "sample",
    [
        "{'access_token': 'abc def ghi'}",
        '{"client_secret": "s3cr3t value"}',
        "aws_secret_access_key=AKIAABCDEFGH1234",
        "private_key: 'MIIEvQIBADANBg'",
        "Authorization: Bearer zzzzzzzzzzzz",
        "my_api_key=xyz987654",
    ],
)
def test_redaction_dict_reprs_prefixed_and_quoted(sample):
    out = redact_text(sample)
    for secret in ("abc def ghi", "s3cr3t value", "AKIAABCDEFGH1234", "MIIEvQIBADANBg", "zzzzzzzzzzzz", "xyz987654"):
        assert secret not in out


def test_redaction_bounded_on_huge_input_and_truncation_drops_partial_token():
    import time

    huge = ("a" * 64 + "@") * 50_000 + " password=tail"
    start = time.perf_counter()
    out = redact_text(huge)
    assert time.perf_counter() - start < 1.0
    assert len(out) <= 512
    split = "x " * 2047 + "token=SECRETSPLITVALUE"
    assert "SECRETSPLIT" not in redact_text(split, max_length=10_000)


def test_translate_extra_forbidden_does_not_echo_key():
    from pydantic import ConfigDict

    class M(BaseModel):
        model_config = ConfigDict(extra="forbid")
        a: int = 1

    try:
        M.model_validate({"bob@example.com": 1, "weird key!": 2})
    except Exception as exc:
        err = E.translate_exception(exc)
    rendered = str(err.to_dict())
    assert "bob@example.com" not in rendered and "weird key" not in rendered
    assert "<unknown>" in err.details["fields"]


@pytest.mark.parametrize(
    ("sample", "secret"),
    [
        ("token=" + "Z" * 900, "Z" * 10),
        ('password="it\'s a \\"secret\\" value"', "secret"),
        ("client_secret='unterminated value runs to end with spaces", "unterminated"),
        ('api_key="line one\nline two"', "line two"),
        ("lat/lon 51.507351234567891, -0.127758123456789", "507351234"),
        ("point 151.12345678, 23.98765432", "12345678"),
    ],
)
def test_redaction_fails_closed_on_long_quoted_and_precise_values(sample, secret):
    assert secret not in redact_text(sample, max_length=10_000)


@pytest.mark.parametrize(
    ("sample", "secrets"),
    [
        ('password="abc\\" token="LEAKME1"', ["abc", "LEAKME1"]),
        ('password="abc\\\ncontinued" next', ["continued"]),
        ('client_secret="ends with backslash\\', ["ends with backslash"]),
        ("password='first' token='SECOND2'", ["first", "SECOND2"]),
    ],
)
def test_quoted_redaction_conservative_on_escapes(sample, secrets):
    out = redact_text(sample, max_length=10_000)
    for secret in secrets:
        assert secret not in out


@pytest.mark.parametrize("sample", ['{"password": "x y"}', "{'client_secret': 'q'}", 'token="abc"'])
def test_detector_flags_quoted_secrets(sample):
    assert contains_sensitive_pattern(sample)
