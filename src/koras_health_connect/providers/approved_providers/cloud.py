"""Generic declarative cloud provider adapter (ADR-010; supports HC-SDK-001/005/006/008/009/011, 052, 059).

A provider integration is a ``CloudProviderSpec``: base URL, one endpoint per category, paging style
and a mapping function from one response item to canonical records. The adapter handles bearer
authentication (via a token callback that refreshes per connection), opaque cursors, rate limits
(429 + Retry-After), 401 → one refresh then re-authorization, 403 → authorization error and 5xx →
temporarily unavailable. It always ``requires_network``, so it can only be ENABLED for an APPROVED
source with live access in a network-enabled production configuration.

No provider-specific spec ships with the SDK: none of the named providers has an approved agreement,
entitlement and field matrix yet (see docs/implementation/provider-compliance-matrix.md). Tests use
the fabricated ``example_cloud`` spec only.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import Any

from koras_health_connect._version import __version__
from koras_health_connect.abstractions.adapter import (
    AdapterDescriptor,
    AuthorizedReadRequest,
    Capability,
    OpaqueCursor,
    PageDiagnostic,
    ProviderAdapter,
    SourceKind,
    SyncPage,
)
from koras_health_connect.abstractions.contracts import ContractModel, DataCategory, RequestContext
from koras_health_connect.authentication.oauth import map_provider_error
from koras_health_connect.authentication.transport import HttpTransport, require_https
from koras_health_connect.core.cancellation import CancellationToken
from koras_health_connect.core.errors import (
    ContractValidationError,
    HealthConnectError,
    ReauthorizationRequiredError,
    TransportError,
)
from koras_health_connect.models import CanonicalRecord


class PagingStyle(StrEnum):
    CURSOR = "cursor"  # response carries an opaque next token
    OFFSET = "offset"


class EndpointSpec(ContractModel):
    category: DataCategory
    path: str
    items_field: str = "items"
    next_field: str = "next"
    start_param: str = "start"
    end_param: str = "end"
    cursor_param: str = "cursor"
    limit_param: str = "limit"
    history_days: int | None = None


Mapper = Callable[[dict[str, Any], RequestContext], list[CanonicalRecord]]


class CloudProviderSpec(ContractModel):
    model_config = {"arbitrary_types_allowed": True, "frozen": True, "extra": "forbid"}

    source_id: str
    adapter_id: str
    base_url: str
    endpoints: tuple[EndpointSpec, ...]
    paging: PagingStyle = PagingStyle.CURSOR
    max_page_size: int = 100


TokenProvider = Callable[[RequestContext, bool], str]
"""(ctx, force_refresh) -> bearer access token. Implemented with ConnectionManager.access_token."""


class CloudProviderAdapter(ProviderAdapter):
    def __init__(
        self, spec: CloudProviderSpec, mapper: Mapper, transport: HttpTransport, tokens: TokenProvider
    ) -> None:
        require_https(spec.base_url)
        self._spec = spec
        self._mapper = mapper
        self._transport = transport
        self._tokens = tokens
        self._descriptor = AdapterDescriptor(
            adapter_id=spec.adapter_id,
            source_id=spec.source_id,
            source_kind=SourceKind.PROVIDER,
            adapter_version=__version__,
            requires_network=True,
            max_page_size=spec.max_page_size,
            capabilities=tuple(Capability(category=e.category, history_days=e.history_days) for e in spec.endpoints),
        )

    @property
    def descriptor(self) -> AdapterDescriptor:
        return self._descriptor

    def _endpoint(self, request: AuthorizedReadRequest) -> EndpointSpec:
        cats = request.query.categories
        matches = [e for e in self._spec.endpoints if e.category in cats]
        if len(matches) != 1:
            raise ContractValidationError(
                "Cloud adapter reads one endpoint category per query.", details={"check": "categories"}
            )
        return matches[0]

    @staticmethod
    def _encode(value: str, category: DataCategory) -> OpaqueCursor:
        return OpaqueCursor(value=base64.urlsafe_b64encode(json.dumps({"c": category, "n": value}).encode()).decode())

    @staticmethod
    def _decode(cursor: OpaqueCursor | None, category: DataCategory) -> str | None:
        if cursor is None:
            return None
        try:
            data = json.loads(base64.urlsafe_b64decode(cursor.value.encode()))
        except (ValueError, TypeError) as exc:
            raise ContractValidationError("Invalid continuation cursor.") from exc
        if data.get("c") != category or not isinstance(data.get("n"), str):
            raise ContractValidationError("Cursor does not match this query.")
        return str(data["n"])[:1024]

    def _read_page(self, request: AuthorizedReadRequest, cancel: CancellationToken) -> SyncPage:
        ep = self._endpoint(request)
        q = request.query
        params = {ep.limit_param: str(min(q.page_size, self._spec.max_page_size))}
        if q.start:
            params[ep.start_param] = _iso(q.start)
        if q.end:
            params[ep.end_param] = _iso(q.end)
        token_value = self._decode(q.cursor, ep.category)
        if token_value is not None:
            params[ep.cursor_param] = token_value
        url = self._spec.base_url.rstrip("/") + "/" + ep.path.lstrip("/")
        resp = None
        for attempt in (0, 1):
            cancel.raise_if_cancelled()
            access = self._tokens(request.context, attempt == 1)
            try:
                resp = self._transport.request(
                    "GET",
                    url,
                    params=params,
                    headers={"Authorization": f"Bearer {access}", "Accept": "application/json"},
                )
            except HealthConnectError:
                raise
            except Exception as exc:
                raise TransportError() from exc
            if resp.status != 401:
                break
        assert resp is not None
        if resp.status == 401:
            raise ReauthorizationRequiredError()
        if resp.status != 200:
            raise map_provider_error(resp)
        body = resp.json_body()
        if not isinstance(body, dict) or not isinstance(body.get(ep.items_field), list):
            raise ContractValidationError("Provider response missing items.", details={"check": "response_shape"})
        items = body[ep.items_field]
        limit = min(q.page_size, self._spec.max_page_size)
        if len(items) > limit:  # never drop items silently: the cursor would move past them
            raise ContractValidationError(
                "Provider returned more items than requested.", details={"check": "page_limit_ignored"}
            )
        records: list[CanonicalRecord] = []
        skipped = 0
        for item in items:
            if not isinstance(item, dict):
                skipped += 1
                continue
            try:
                records.extend(self._mapper(item, request.context))
            except (ValueError, ArithmeticError):  # pydantic ValidationError is a ValueError
                skipped += 1
        raw_next = body.get(ep.next_field)
        nxt = raw_next if isinstance(raw_next, str) else ""
        complete = not nxt
        if len(records) > q.page_size:  # a mapper expanded items; fail the page rather than lose records
            raise ContractValidationError(
                "Mapped records exceed the page size; request a smaller page.", details={"check": "page_expansion"}
            )
        diags = (PageDiagnostic(code="ITEMS_SKIPPED", count=skipped),) if skipped else ()
        return SyncPage(
            records=tuple(records),
            complete=complete,
            next_cursor=None if complete else self._encode(nxt, ep.category),
            diagnostics=diags,
        )


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")
