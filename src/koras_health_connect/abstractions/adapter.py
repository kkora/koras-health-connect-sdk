"""Standard provider adapter interface (HC-SDK-083, ADR-005).

Adapters implement ``_read_page``. Callers never invoke it directly: the public
``read_page`` verifies an ``AuthorizedReadRequest`` that only the SDK's policy engine can produce
(HMAC-sealed decision + request binding), checks cancellation and capabilities, and validates
that returned records belong to the request's scope and source. A caller holding an adapter
object therefore cannot obtain data by constructing a request by hand.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Protocol

from pydantic import Field, StringConstraints, field_validator, model_validator

from koras_health_connect.abstractions.contracts import (
    ADAPTER_CONTRACT_VERSION,
    ContractModel,
    DataCategory,
    Operation,
    RequestContext,
    SourceId,
)
from koras_health_connect.core.cancellation import NEVER_CANCELLED, CancellationToken
from koras_health_connect.core.errors import (
    AuthorizationError,
    HealthConnectError,
    IntegrityError,
    PolicyDeniedError,
    SourceUnavailableError,
    translate_exception,
)
from koras_health_connect.models import AnyRecord
from koras_health_connect.privacy.engine import AccessDecision


class SourceKind(StrEnum):
    SYNTHETIC = "synthetic"
    FILE = "file"
    PROVIDER = "provider"
    NATIVE = "native"


class Capability(ContractModel):
    category: DataCategory
    history_days: int | None = Field(default=None, ge=0)
    supports_cursor: bool = True
    notes: Annotated[str, StringConstraints(max_length=256)] = ""


class AdapterDescriptor(ContractModel):
    adapter_id: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_.-]{1,63}$")]
    source_id: SourceId
    source_kind: SourceKind
    adapter_version: Annotated[str, StringConstraints(max_length=32)]
    contract_version: Annotated[str, StringConstraints(pattern=r"^\d+\.\d+$")] = ADAPTER_CONTRACT_VERSION
    capabilities: tuple[Capability, ...]
    requires_network: bool = False
    max_page_size: int = Field(default=500, ge=1, le=10_000)

    @model_validator(mode="after")
    def _caps(self) -> AdapterDescriptor:
        cats = [c.category for c in self.capabilities]
        if not cats or len(cats) != len(set(cats)):
            raise ValueError("capabilities must be non-empty and unique per category")
        return self

    @property
    def categories(self) -> frozenset[DataCategory]:
        return frozenset(c.category for c in self.capabilities)


class OpaqueCursor(ContractModel):
    """Opaque continuation token. Adapters must not encode tokens or health values in it."""

    value: Annotated[str, StringConstraints(min_length=1, max_length=2048)] = Field(repr=False)

    def __repr__(self) -> str:
        return "OpaqueCursor([opaque])"

    __str__ = __repr__


class ReadQuery(ContractModel):
    categories: frozenset[DataCategory]
    start: datetime | None = None
    end: datetime | None = None
    cursor: OpaqueCursor | None = None
    page_size: int = Field(default=100, ge=1, le=10_000)

    @field_validator("start", "end")
    @classmethod
    def _aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("query bounds must be timezone-aware")
        return v

    @model_validator(mode="after")
    def _window(self) -> ReadQuery:
        if not self.categories:
            raise ValueError("query must request at least one category")
        if self.start and self.end and self.end <= self.start:
            raise ValueError("query end must be after start")
        return self


class PageDiagnostic(ContractModel):
    code: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{2,63}$")]
    count: int = Field(default=1, ge=0)


class SyncPage(ContractModel):
    records: tuple[AnyRecord, ...] = Field(default=(), max_length=10_000)
    next_cursor: OpaqueCursor | None = None
    complete: bool
    diagnostics: tuple[PageDiagnostic, ...] = ()

    @model_validator(mode="after")
    def _cursor(self) -> SyncPage:
        if self.complete and self.next_cursor is not None:
            raise ValueError("complete pages must not carry a continuation cursor")
        if not self.complete and self.next_cursor is None:
            raise ValueError("incomplete pages require a continuation cursor")
        return self


class ReadAuthority(Protocol):
    """What an adapter needs from the policy engine (implemented by ``PolicyEngine``)."""

    def verify(
        self,
        decision: AccessDecision,
        ctx: RequestContext,
        *,
        operation: Operation | None = None,
        required_scope: str | None = None,
        live_access: bool | None = None,
        upstream: bool | None = None,
    ) -> bool: ...

    def bind_read(self, decision: AccessDecision, ctx: RequestContext, payload: bytes, *, live_access: bool) -> str: ...

    def verify_binding(self, payload: bytes, binding: str) -> bool: ...

    def extension_namespaces(self, source_id: str) -> frozenset[str]: ...


class AuthorizedReadRequest(ContractModel):
    context: RequestContext
    query: ReadQuery
    decision: AccessDecision
    binding: str = Field(repr=False)

    @staticmethod
    def binding_payload(ctx: RequestContext, query: ReadQuery, decision: AccessDecision, adapter_id: str) -> bytes:
        query_data = query.model_dump(mode="json")
        query_data["categories"] = sorted(query_data["categories"])
        data = {
            "ctx": ctx.model_dump(mode="json"),
            "query": query_data,
            "decision_id": decision.decision_id,
            "adapter_id": adapter_id,
        }
        return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


class ProviderAdapter(ABC):
    """Base class for every adapter. Subclasses implement ``descriptor`` and ``_read_page``."""

    _authority: ReadAuthority | None = None

    @property
    @abstractmethod
    def descriptor(self) -> AdapterDescriptor: ...

    @abstractmethod
    def _read_page(self, request: AuthorizedReadRequest, cancel: CancellationToken) -> SyncPage: ...

    def bind_authority(self, authority: ReadAuthority) -> None:
        """Called by the registry at registration. An adapter can be bound only once."""
        if self._authority is not None and self._authority is not authority:
            raise AuthorizationError("Adapter is already bound to a different SDK instance.")
        self._authority = authority

    def read_page(self, request: AuthorizedReadRequest, cancel: CancellationToken = NEVER_CANCELLED) -> SyncPage:
        authority = self._authority
        if authority is None:
            raise PolicyDeniedError("Adapter is not registered with an SDK instance.")
        if not isinstance(request, AuthorizedReadRequest):
            raise PolicyDeniedError("An authorized read request is required.")
        desc = self.descriptor
        ctx, query, decision = request.context, request.query, request.decision
        payload = AuthorizedReadRequest.binding_payload(ctx, query, decision, desc.adapter_id)
        if not authority.verify(
            decision, ctx, operation=Operation.READ, live_access=desc.requires_network or None
        ) or not authority.verify_binding(payload, request.binding):
            raise PolicyDeniedError("Read request is not authorized for this adapter.")
        if ctx.source_id != desc.source_id or not query.categories <= decision.categories:
            raise PolicyDeniedError("Read request scope does not match its authorization.")
        unsupported = query.categories - desc.categories
        if unsupported:
            raise SourceUnavailableError(
                code="HC-UNAV-002", details={"categories": ",".join(sorted(c.value for c in unsupported))}
            )
        cancel.raise_if_cancelled()
        try:
            page = self._read_page(request, cancel)
        except HealthConnectError:
            raise
        except Exception as exc:
            raise translate_exception(exc, correlation_id=ctx.correlation_id) from exc
        cancel.raise_if_cancelled()
        self._validate_page(page, request)
        return page

    def _validate_page(self, page: SyncPage, request: AuthorizedReadRequest) -> None:
        ctx = request.context
        if not isinstance(page, SyncPage):
            raise IntegrityError("Adapter returned an invalid page.")
        if len(page.records) > request.query.page_size:
            raise IntegrityError("Adapter returned more records than requested.")
        for record in page.records:
            if (record.scope.tenant_id, record.scope.subject_id) != (ctx.tenant_id, ctx.subject_id):
                raise IntegrityError("Adapter returned a record outside the request scope.")
            if record.provenance.source_id != self.descriptor.source_id:
                raise IntegrityError("Adapter returned a record with foreign provenance.")
            if not record.required_categories <= request.decision.categories:
                raise IntegrityError("Adapter returned data outside the authorized categories.")
            if record.extensions:
                allowed = self._authority.extension_namespaces(ctx.source_id) if self._authority else frozenset()
                if any(e.namespace not in allowed for e in record.extensions):
                    raise IntegrityError("Adapter returned an unapproved provider extension.")

    def __repr__(self) -> str:
        return f"{type(self).__name__}(adapter_id={self.descriptor.adapter_id!r})"


def authorize_read(
    authority: ReadAuthority,
    decision: AccessDecision,
    ctx: RequestContext,
    query: ReadQuery,
    adapter_id: str,
    *,
    live_access: bool = False,
) -> AuthorizedReadRequest:
    """Build a sealed read request. The authority verifies the decision before binding it."""
    if not decision.allowed:
        raise PolicyDeniedError()
    if not query.categories <= decision.categories:
        raise PolicyDeniedError("Query exceeds the authorized categories.")
    payload = AuthorizedReadRequest.binding_payload(ctx, query, decision, adapter_id)
    binding = authority.bind_read(decision, ctx, payload, live_access=live_access)
    return AuthorizedReadRequest(context=ctx, query=query, decision=decision, binding=binding)
