"""Webhook verification and dispatch primitives (HC-SDK-053).

The consumer owns the HTTPS endpoint, the webhook secrets and job dispatch. The SDK verifies a
delivery (HMAC-SHA256 over ``timestamp + separator + body``, hex or base64, constant-time compare),
enforces a timestamp tolerance and rejects replays, then resolves the provider account to a consumer
subject through ``AccountMapping``. A valid event yields a ``SyncTrigger`` (what to synchronize and for
whom); it never mutates stored data directly. Provider-specific signature schemes are configured per
approved provider (none ships enabled).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import threading
from collections import OrderedDict
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Annotated

from pydantic import Field, StringConstraints

from koras_health_connect.abstractions.contracts import (
    ContractModel,
    DataCategory,
    Destination,
    Purpose,
    RequestContext,
)
from koras_health_connect.connections.manager import AccountMapping
from koras_health_connect.core.clock import Clock, SystemClock
from koras_health_connect.core.errors import AuthorizationError, ContractValidationError


class SignatureEncoding(StrEnum):
    HEX = "hex"
    BASE64 = "base64"


class SignatureScheme(ContractModel):
    signature_header: str
    timestamp_header: str
    encoding: SignatureEncoding = SignatureEncoding.HEX
    separator: str = ""  # bytes between timestamp and body in the signed payload ("" or ".")
    tolerance_seconds: int = Field(default=300, ge=1, le=3600)
    timestamp_unit: str = "seconds"  # "seconds" | "milliseconds"


class WebhookEvent(ContractModel):
    source_id: str
    event_id: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    event_type: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    account_id: Annotated[str, StringConstraints(min_length=1, max_length=256)] = Field(repr=False)
    category: DataCategory
    occurred_at: datetime | None = None


class SyncTrigger(ContractModel):
    """Instruction for the consumer's job system: run an incremental sync for this context."""

    context: RequestContext
    categories: frozenset[DataCategory]
    event_id: str


EventParser = Callable[[bytes], WebhookEvent]


class WebhookVerifier:
    def __init__(
        self,
        source_id: str,
        scheme: SignatureScheme,
        secret: Callable[[], bytes],
        *,
        clock: Clock | None = None,
        replay_cache_size: int = 10_000,
    ) -> None:
        self.source_id = source_id
        self._scheme = scheme
        self._secret = secret
        self._clock = clock or SystemClock()
        self._seen: OrderedDict[str, datetime] = OrderedDict()
        self._max = replay_cache_size
        self._lock = threading.Lock()

    def verify(self, headers: Mapping[str, str], body: bytes) -> None:
        """Raise HC-AUTH-003 unless signature, timestamp and freshness are valid and not replayed."""
        low = {k.lower(): v for k, v in headers.items()}
        sig = low.get(self._scheme.signature_header.lower())
        ts_raw = low.get(self._scheme.timestamp_header.lower())
        if not sig or not ts_raw or len(sig) > 512 or len(ts_raw) > 32:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "missing_signature"})
        try:
            ts_num = int(ts_raw)
        except ValueError as exc:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "bad_timestamp"}) from exc
        seconds = ts_num / 1000 if self._scheme.timestamp_unit == "milliseconds" else ts_num
        now = self._clock.now()
        try:
            sent = datetime.fromtimestamp(seconds, tz=UTC)
        except (OverflowError, OSError, ValueError) as exc:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "bad_timestamp"}) from exc
        if abs((now - sent).total_seconds()) > self._scheme.tolerance_seconds:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "timestamp_skew"})
        payload = ts_raw.encode() + self._scheme.separator.encode() + body
        mac = hmac.new(self._secret(), payload, hashlib.sha256).digest()
        expected = mac.hex() if self._scheme.encoding is SignatureEncoding.HEX else base64.b64encode(mac).decode()
        candidate = sig.strip()
        if self._scheme.encoding is SignatureEncoding.HEX:
            candidate = candidate.lower()
        if not hmac.compare_digest(expected, candidate):
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "bad_signature"})
        replay_key = hashlib.sha256(candidate.encode()).hexdigest()
        with self._lock:
            cutoff = now - timedelta(seconds=2 * self._scheme.tolerance_seconds)
            while self._seen and next(iter(self._seen.values())) < cutoff:
                self._seen.popitem(last=False)
            if replay_key in self._seen:
                raise AuthorizationError(code="HC-AUTH-003", details={"reason": "replay"})
            self._seen[replay_key] = now
            if len(self._seen) > self._max:
                self._seen.popitem(last=False)


class WebhookDispatcher:
    """Verify, parse and resolve a delivery into a scoped ``SyncTrigger`` for one tenant."""

    def __init__(
        self,
        verifier: WebhookVerifier,
        parser: EventParser,
        accounts: AccountMapping,
        *,
        tenant_id: str,
        max_body_bytes: int = 256 * 1024,
    ) -> None:
        self._verifier = verifier
        self._parser = parser
        self._accounts = accounts
        self._tenant = tenant_id
        self._max = max_body_bytes

    def handle(self, headers: Mapping[str, str], body: bytes) -> SyncTrigger:
        if len(body) > self._max:
            raise ContractValidationError("Webhook body too large.", code="HC-VAL-002")
        self._verifier.verify(headers, body)
        try:
            event = self._parser(body)
        except (ValueError, KeyError, TypeError) as exc:
            raise ContractValidationError("Webhook payload not understood.") from exc
        if event.source_id != self._verifier.source_id:
            raise AuthorizationError(code="HC-AUTH-003", details={"reason": "source_mismatch"})
        binding = self._accounts.resolve(self._tenant, event.source_id, event.account_id)
        if binding is None:
            raise AuthorizationError(code="HC-AUTH-002", details={"reason": "unknown_account"})
        ctx = RequestContext(
            tenant_id=binding.tenant_id,
            subject_id=binding.subject_id,
            source_id=binding.source_id,
            connection_id=binding.connection_id,
            purpose=Purpose.SYNC,
            destination=Destination.CONSUMER_STORAGE,
        )
        return SyncTrigger(context=ctx, categories=frozenset({event.category}), event_id=event.event_id)
