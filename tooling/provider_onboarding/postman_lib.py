"""Small, dependency-free builders for Postman Collection v2.1 and environment files (HC-SDK-090).

Used by ``build_package.py``. Every identifier is derived from a fixed UUID namespace so regenerated files diff
cleanly, and every request carries generated, non-logging assertions. Nothing here performs network access.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any

SCHEMA_V21 = "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
NS = uuid.UUID("0c6f3e0e-5d7b-4a0e-9a51-6b1d2f4c8e21")

# Methods a request in this package may use. Writes are limited to token endpoints, listed per collection.
READ_METHODS = frozenset({"GET"})


def stable_id(*parts: str) -> str:
    return str(uuid.uuid5(NS, "/".join(parts)))


@dataclass(frozen=True)
class Param:
    key: str
    value: str
    description: str = ""
    disabled: bool = False


@dataclass(frozen=True)
class Req:
    """One request template. ``url`` is the raw URL with ``{{variables}}``; query parameters go in ``query``."""

    name: str
    method: str
    url: str
    description: str
    query: tuple[Param, ...] = ()
    headers: tuple[Param, ...] = ()
    form: tuple[Param, ...] | None = None  # application/x-www-form-urlencoded body
    raw_json: str | None = None
    auth: dict[str, Any] | None = None  # None inherits from the parent; {"type": "noauth"} disables auth
    tests: tuple[str, ...] = ()
    prerequest: tuple[str, ...] = ()
    features: tuple[str, ...] = ()


@dataclass(frozen=True)
class Folder:
    name: str
    description: str
    items: tuple[Req | Folder, ...] = ()
    prerequest: tuple[str, ...] = ()
    auth: dict[str, Any] | None = None


@dataclass
class Collection:
    name: str
    description: str
    items: list[Req | Folder]
    variables: list[Param] = field(default_factory=list)
    auth: dict[str, Any] | None = None
    prerequest: tuple[str, ...] = ()
    tests: tuple[str, ...] = ()


def _url(raw: str, query: tuple[Param, ...]) -> dict[str, Any] | str:
    enabled = [q for q in query if not q.disabled]
    full = raw + ("?" + "&".join(f"{q.key}={q.value}" for q in enabled) if enabled else "")
    out: dict[str, Any] = {"raw": full}
    if raw.startswith("{{") and raw.endswith("}}") and raw.count("{{") == 1 and not query:
        return full  # the whole URL is one variable: a string URL lets Postman parse the resolved value
    if raw.startswith("{{"):
        host, _, path = raw.partition("}}")
        out["host"] = [host + "}}"]
        out["path"] = [p for p in path.split("/") if p]
    elif "://" in raw:
        scheme, _, rest = raw.partition("://")
        host, _, path = rest.partition("/")
        out["protocol"] = scheme
        out["host"] = host.split(".")
        out["path"] = [p for p in path.split("/") if p]
    if query:
        out["query"] = [
            {"key": q.key, "value": q.value, "description": q.description, **({"disabled": True} if q.disabled else {})}
            for q in query
        ]
    return out


def _event(listen: str, lines: tuple[str, ...], *ids: str) -> dict[str, Any]:
    return {
        "listen": listen,
        "script": {"id": stable_id(*ids, listen), "type": "text/javascript", "exec": list(lines)},
    }


def _request_item(req: Req, path: tuple[str, ...]) -> dict[str, Any]:
    ids = (*path, req.name)
    desc = req.description
    if req.features:
        desc += "\n\nFeatures: " + ", ".join(req.features)
    request: dict[str, Any] = {
        "method": req.method,
        "header": [
            {"key": h.key, "value": h.value, "description": h.description, **({"disabled": True} if h.disabled else {})}
            for h in req.headers
        ],
        "url": _url(req.url, req.query),
        "description": desc,
    }
    if req.form is not None:
        request["body"] = {
            "mode": "urlencoded",
            "urlencoded": [
                {"key": f.key, "value": f.value, "description": f.description, "type": "text"} for f in req.form
            ],
        }
    elif req.raw_json is not None:
        request["body"] = {"mode": "raw", "raw": req.raw_json, "options": {"raw": {"language": "json"}}}
    if req.auth is not None:
        request["auth"] = req.auth
    events = []
    if req.prerequest:
        events.append(_event("prerequest", req.prerequest, *ids))
    if req.tests:
        events.append(_event("test", req.tests, *ids))
    return {"id": stable_id(*ids), "name": req.name, "event": events, "request": request, "response": []}


def _item(node: Req | Folder, path: tuple[str, ...]) -> dict[str, Any]:
    if isinstance(node, Req):
        return _request_item(node, path)
    ids = (*path, node.name)
    out: dict[str, Any] = {
        "id": stable_id(*ids),
        "name": node.name,
        "description": node.description,
        "item": [_item(child, ids) for child in node.items],
    }
    if node.prerequest:
        out["event"] = [_event("prerequest", node.prerequest, *ids)]
    if node.auth is not None:
        out["auth"] = node.auth
    return out


def collection_json(col: Collection) -> dict[str, Any]:
    out: dict[str, Any] = {
        "info": {
            "_postman_id": stable_id(col.name),
            "name": col.name,
            "description": col.description,
            "schema": SCHEMA_V21,
        },
        "item": [_item(node, (col.name,)) for node in col.items],
        "variable": [
            {"key": v.key, "value": v.value, "type": "string", "description": v.description} for v in col.variables
        ],
    }
    if col.auth is not None:
        out["auth"] = col.auth
    events = []
    if col.prerequest:
        events.append(_event("prerequest", col.prerequest, col.name))
    if col.tests:
        events.append(_event("test", col.tests, col.name))
    if events:
        out["event"] = events
    return out


@dataclass(frozen=True)
class EnvVar:
    key: str
    value: str
    description: str
    secret: bool = False  # Postman "secret" type masks the value; secrets themselves live in the vault


def environment_json(name: str, values: list[EnvVar]) -> dict[str, Any]:
    return {
        "id": stable_id("environment", name),
        "name": name,
        "values": [
            {
                "key": v.key,
                "value": v.value,
                "type": "secret" if v.secret else "default",
                "enabled": True,
                "description": v.description,
            }
            for v in values
        ],
        "_postman_variable_scope": "environment",
    }


def dumps(doc: dict[str, Any]) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def oauth2_auth(params: dict[str, Any]) -> dict[str, Any]:
    """Postman v2.1 OAuth 2.0 auth block. Values are templates (vault references, variables), never secrets."""
    return {
        "type": "oauth2",
        "oauth2": [
            {
                "key": k,
                "value": v,
                "type": "boolean" if isinstance(v, bool) else "any" if not isinstance(v, str) else "string",
            }
            for k, v in params.items()
        ],
    }


def bearer_auth(token_template: str) -> dict[str, Any]:
    return {"type": "bearer", "bearer": [{"key": "token", "value": token_template, "type": "string"}]}


NOAUTH: dict[str, Any] = {"type": "noauth"}
