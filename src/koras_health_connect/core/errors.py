"""Typed SDK errors with stable codes and safe outward messages (HC-SDK-086).

Rules:
- Every error has a stable ``code``, a ``category`` and an explicit ``retryable`` flag.
- ``safe_message`` is the only text intended for logs or API responses. The original cause is
  kept on ``__cause__`` for in-process debugging but is never rendered by ``str()``,
  ``to_dict()`` or ``repr()``.
"""

from __future__ import annotations

import re
import uuid
from enum import StrEnum
from typing import Any

from koras_health_connect.core.redaction import redact_text


class ErrorCategory(StrEnum):
    VALIDATION = "validation"
    AUTHORIZATION = "authorization"
    POLICY = "policy"
    TRANSPORT = "transport"
    TRANSIENT = "transient"
    RATE_LIMIT = "rate_limit"
    UNAVAILABLE = "unavailable"
    CANCELLED = "cancelled"
    CONFIGURATION = "configuration"
    CONFLICT = "conflict"
    NOT_FOUND = "not_found"
    INTEGRITY = "integrity"
    INTERNAL = "internal"


#: Stable error code catalogue. Codes are never reused for a different meaning.
ERROR_CODES: dict[str, tuple[ErrorCategory, bool, str]] = {
    # code: (category, retryable, default safe message)
    "HC-VAL-001": (ErrorCategory.VALIDATION, False, "Input failed validation."),
    "HC-VAL-002": (ErrorCategory.VALIDATION, False, "Input exceeds a configured limit."),
    "HC-VAL-003": (ErrorCategory.VALIDATION, False, "Unsupported or unrecognized input format."),
    "HC-VAL-004": (ErrorCategory.VALIDATION, False, "Ambiguous or non-existent local time."),
    "HC-VAL-005": (ErrorCategory.VALIDATION, False, "Incompatible or unknown unit."),
    "HC-VAL-006": (ErrorCategory.VALIDATION, False, "Continuation cursor expired; an explicit reset is required."),
    "HC-AUTH-001": (ErrorCategory.AUTHORIZATION, False, "Request context is missing or inconsistent."),
    "HC-AUTH-002": (ErrorCategory.AUTHORIZATION, False, "Cross-scope access is not permitted."),
    "HC-AUTH-003": (ErrorCategory.AUTHORIZATION, False, "Authorization flow failed."),
    "HC-AUTH-004": (ErrorCategory.AUTHORIZATION, False, "Re-authorization is required."),
    "HC-POL-001": (ErrorCategory.POLICY, False, "Access denied by data access policy."),
    "HC-POL-002": (ErrorCategory.POLICY, False, "Source is disabled or on policy hold."),
    "HC-POL-003": (ErrorCategory.POLICY, False, "Consent is missing, expired or revoked."),
    "HC-POL-004": (ErrorCategory.POLICY, False, "Policy evaluation failed; access denied."),
    "HC-POL-005": (ErrorCategory.POLICY, False, "Required audit sink unavailable; operation blocked."),
    "HC-TRN-001": (ErrorCategory.TRANSPORT, False, "Network access is disabled."),
    "HC-TRN-002": (ErrorCategory.TRANSPORT, True, "Transport error."),
    "HC-TMP-001": (ErrorCategory.TRANSIENT, True, "Temporary failure; retry later."),
    "HC-RATE-001": (ErrorCategory.RATE_LIMIT, True, "Rate limit reached."),
    "HC-UNAV-001": (ErrorCategory.UNAVAILABLE, True, "Source temporarily unavailable."),
    "HC-UNAV-002": (ErrorCategory.UNAVAILABLE, False, "Capability not supported by source."),
    "HC-CAN-001": (ErrorCategory.CANCELLED, False, "Operation cancelled."),
    "HC-CFG-001": (ErrorCategory.CONFIGURATION, False, "Invalid SDK configuration."),
    "HC-CFG-002": (ErrorCategory.CONFIGURATION, False, "Incompatible adapter or extension."),
    "HC-CON-001": (ErrorCategory.CONFLICT, True, "Concurrent modification detected."),
    "HC-CON-002": (ErrorCategory.CONFLICT, False, "Identity collision."),
    "HC-NF-001": (ErrorCategory.NOT_FOUND, False, "Requested item not found."),
    "HC-INT-001": (ErrorCategory.INTEGRITY, False, "Integrity check failed."),
    "HC-INT-002": (ErrorCategory.INTEGRITY, False, "Durable acknowledgment invalid; checkpoint not advanced."),
    "HC-SYS-001": (ErrorCategory.INTERNAL, False, "Internal SDK error."),
}


class HealthConnectError(Exception):
    """Base class for all SDK errors."""

    default_code = "HC-SYS-001"

    def __init__(
        self,
        safe_message: str | None = None,
        *,
        code: str | None = None,
        retry_after: float | None = None,
        correlation_id: str | None = None,
        details: dict[str, str | int | float | bool] | None = None,
    ) -> None:
        self.code = code or self.default_code
        if self.code not in ERROR_CODES:
            raise ValueError(f"unknown error code {self.code!r}")
        category, retryable, default_msg = ERROR_CODES[self.code]
        self.category: ErrorCategory = category
        self.retryable: bool = retryable
        self.safe_message: str = redact_text(safe_message) if safe_message else default_msg
        self.retry_after = retry_after
        self.correlation_id = correlation_id or uuid.uuid4().hex
        # details must be low-cardinality and value-free (field names, counts, limits).
        self.details = {k: v for k, v in (details or {}).items() if isinstance(v, (str, int, float, bool))}
        super().__init__(self.safe_message)

    def __str__(self) -> str:
        return f"{self.code}: {self.safe_message}"

    def __repr__(self) -> str:
        return f"{type(self).__name__}(code={self.code!r}, category={self.category.value!r})"

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "code": self.code,
            "category": self.category.value,
            "retryable": self.retryable,
            "message": self.safe_message,
            "correlation_id": self.correlation_id,
        }
        if self.retry_after is not None:
            out["retry_after"] = self.retry_after
        if self.details:
            out["details"] = {k: (redact_text(v) if isinstance(v, str) else v) for k, v in self.details.items()}
        return out


class ContractValidationError(HealthConnectError):
    default_code = "HC-VAL-001"


class LimitExceededError(ContractValidationError):
    default_code = "HC-VAL-002"


class UnsupportedFormatError(ContractValidationError):
    default_code = "HC-VAL-003"


class AmbiguousTimeError(ContractValidationError):
    default_code = "HC-VAL-004"


class UnitError(ContractValidationError):
    default_code = "HC-VAL-005"


class CursorExpiredError(ContractValidationError):
    default_code = "HC-VAL-006"


class AuthorizationError(HealthConnectError):
    default_code = "HC-AUTH-001"


class ScopeViolationError(AuthorizationError):
    default_code = "HC-AUTH-002"


class ReauthorizationRequiredError(AuthorizationError):
    default_code = "HC-AUTH-004"


class PolicyDeniedError(HealthConnectError):
    default_code = "HC-POL-001"


class TransportError(HealthConnectError):
    default_code = "HC-TRN-002"


class NetworkDisabledError(TransportError):
    default_code = "HC-TRN-001"


class TransientError(HealthConnectError):
    default_code = "HC-TMP-001"


class RateLimitedError(HealthConnectError):
    default_code = "HC-RATE-001"


class SourceUnavailableError(HealthConnectError):
    default_code = "HC-UNAV-001"


class OperationCancelledError(HealthConnectError):
    default_code = "HC-CAN-001"


class ConfigurationError(HealthConnectError):
    default_code = "HC-CFG-001"


class ConcurrencyConflictError(HealthConnectError):
    default_code = "HC-CON-001"


class NotFoundError(HealthConnectError):
    default_code = "HC-NF-001"


class IntegrityError(HealthConnectError):
    default_code = "HC-INT-001"


_SAFE_LOC = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def _safe_loc(error: Any) -> str:
    """Render a validation error location without echoing attacker-controlled keys.

    Integer indexes are kept; identifier-like components are kept; anything else (dict keys,
    unexpected field names) becomes ``<key>``. For ``extra_forbidden`` the offending name is
    always replaced, since it is input-controlled by definition.
    """
    loc = list(error.get("loc", ()))
    if error.get("type") == "extra_forbidden" and loc:
        loc[-1] = "<unknown>"
    parts = []
    for part in loc[:8]:
        if isinstance(part, int):
            parts.append(str(part))
        elif isinstance(part, str) and (part in ("<unknown>",) or _SAFE_LOC.match(part)):
            parts.append(part)
        else:
            parts.append("<key>")
    return ".".join(parts)


def translate_exception(exc: BaseException, *, correlation_id: str | None = None) -> HealthConnectError:
    """Map any exception to a typed SDK error without leaking its message.

    SDK errors pass through. Pydantic validation errors report field locations only (never
    input values). Cancellation maps to HC-CAN-001, timeouts to transient. Everything else
    becomes HC-SYS-001 with the original kept only as ``__cause__``.
    """
    import asyncio

    from pydantic import ValidationError as PydanticValidationError

    if isinstance(exc, HealthConnectError):
        return exc
    err: HealthConnectError
    if isinstance(exc, PydanticValidationError):
        fields = sorted({_safe_loc(e) for e in exc.errors()})
        err = ContractValidationError(
            "Input failed validation.",
            correlation_id=correlation_id,
            details={"fields": ",".join(fields)[:256], "error_count": exc.error_count()},
        )
    elif isinstance(exc, (asyncio.CancelledError, KeyboardInterrupt)):
        err = OperationCancelledError(correlation_id=correlation_id)
    elif isinstance(exc, TimeoutError):
        err = TransientError("Operation timed out.", correlation_id=correlation_id)
    elif isinstance(exc, (ConnectionError, OSError)):
        err = TransportError(correlation_id=correlation_id)
    else:
        err = HealthConnectError(correlation_id=correlation_id)
    err.__cause__ = exc
    return err


#: Public name for safe validation-error location rendering.
safe_error_location = _safe_loc
