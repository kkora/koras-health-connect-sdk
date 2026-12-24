"""HTTP transport abstraction (ADR-009).

The SDK never imports an HTTP client. Live integrations inject an ``HttpTransport``. The default
``NetworkDisabledTransport`` refuses every request. ``MockTransport`` returns scripted responses
for tests and samples and records requests with secrets masked.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Mapping
from typing import Any, Protocol, runtime_checkable
from urllib.parse import urlsplit

from koras_health_connect.abstractions.contracts import ContractModel
from koras_health_connect.core.errors import ContractValidationError, NetworkDisabledError


class HttpResponse(ContractModel):
    status: int
    headers: dict[str, str] = {}
    body: bytes = b""

    def json_body(self) -> Any:
        try:
            return json.loads(self.body.decode("utf-8")) if self.body else {}
        except (UnicodeDecodeError, ValueError) as exc:
            raise ContractValidationError("Provider response is not valid JSON.") from exc

    def header(self, name: str) -> str | None:
        low = name.lower()
        return next((v for k, v in self.headers.items() if k.lower() == low), None)


@runtime_checkable
class HttpTransport(Protocol):
    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        form: Mapping[str, str] | None = None,
        params: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> HttpResponse: ...


def require_https(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.netloc:
        raise ContractValidationError("Provider endpoints must use https.", details={"check": "scheme"})
    return url


class NetworkDisabledTransport:
    """Default transport: every request fails with HC-TRN-001."""

    def request(self, method: str, url: str, **_: Any) -> HttpResponse:
        raise NetworkDisabledError()


#: Form fields recorded verbatim; every other field (token, code, secrets, assertions...) is masked.
_PUBLIC_FIELDS = frozenset({"grant_type", "token_type_hint", "client_id", "redirect_uri", "scope", "response_type"})


class RecordedRequest(ContractModel):
    method: str
    url: str
    form_keys: tuple[str, ...]
    masked_form: dict[str, str]
    has_authorization: bool


class MockTransport:
    """Scripted transport for tests. Responses for a route are served in order; the last one repeats until
    new responses are scripted (a served repeating response is then replaced). Requests are recorded with
    secret form fields masked."""

    def __init__(self) -> None:
        self._routes: dict[tuple[str, str], list[Callable[[Mapping[str, str]], HttpResponse]]] = {}
        self._served_last: set[tuple[str, str]] = set()
        self.requests: list[RecordedRequest] = []
        self._lock = threading.Lock()

    def add(
        self, method: str, url: str, *responses: HttpResponse | Callable[[Mapping[str, str]], HttpResponse]
    ) -> None:
        handlers = [r if callable(r) else (lambda _f, r=r: r) for r in responses]
        key = (method.upper(), url.split("?", 1)[0])
        with self._lock:
            queue = self._routes.setdefault(key, [])
            if key in self._served_last and len(queue) == 1:
                queue.clear()
            self._served_last.discard(key)
            queue.extend(handlers)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        form: Mapping[str, str] | None = None,
        params: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> HttpResponse:
        require_https(url)
        merged = {**(params or {}), **(form or {})}
        key = (method.upper(), url.split("?", 1)[0])
        with self._lock:
            self.requests.append(
                RecordedRequest(
                    method=method.upper(),
                    url=key[1],
                    form_keys=tuple(sorted(merged)),
                    masked_form={k: (v if k in _PUBLIC_FIELDS else "***") for k, v in merged.items()},
                    has_authorization=bool(headers and any(k.lower() == "authorization" for k in headers)),
                )
            )
            queue = self._routes.get(key)
            if not queue:
                return HttpResponse(status=404, body=b'{"error":"not_found"}')
            if len(queue) > 1:
                handler = queue.pop(0)
            else:
                handler = queue[0]
                self._served_last.add(key)
        return handler(merged)


def json_response(status: int, payload: Any, headers: Mapping[str, str] | None = None) -> HttpResponse:
    return HttpResponse(
        status=status,
        headers={"Content-Type": "application/json", **(headers or {})},
        body=json.dumps(payload).encode(),
    )
