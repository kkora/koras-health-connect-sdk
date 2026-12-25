"""Static checks for the onboarding Postman package (HC-SDK-090). Used by build_package.py and the tests.

Checks: Collection v2.1 shape, read-only methods (writes only to allow-listed token/roll-up endpoints), secrets only
as vault references, every ``{{variable}}`` resolvable, no logging in scripts, every request tested, gated folders
gated, held folders empty, environment secret values empty.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

SCHEMA_V21 = "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
VAR = re.compile(r"\{\{([^{}]+)\}\}")
SET_VAR = re.compile(r"pm\.environment\.set\('([A-Za-z0-9_]+)'")
# POST is allowed only for OAuth/API-key token exchanges, token revocation and Google's read-only roll-up queries.
ALLOWED_POST = re.compile(r"(/token|_token_url\}\}|_revoke_url\}\}|dataPoints:(rollUp|dailyRollUp))$")
SECRETISH = re.compile(
    r"(?i)(client[_-]?secret|api[_-]?key|subscription[_-]?key|password|refresh[_-]?token|^authorization$)"
)
FORBIDDEN_SCRIPT = (
    "console.",
    "postman.setGlobalVariable",
    "pm.globals.set",
    "pm.collectionVariables.set",
    "pm.sendRequest",
    "eval(",
)
HELD = ("Strava", "Oura")


def walk(items: list[dict[str, Any]], trail: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], dict[str, Any]]]:
    for it in items:
        path = (*trail, it["name"])
        yield path, it
        if "item" in it:
            yield from walk(it["item"], path)


def scripts(node: dict[str, Any]) -> list[str]:
    return ["\n".join(e["script"]["exec"]) for e in node.get("event", [])]


def check_collection(col: dict[str, Any], env_keys: set[str]) -> list[str]:
    errors: list[str] = []
    if col.get("info", {}).get("schema") != SCHEMA_V21:
        errors.append("not a Postman Collection v2.1 document")
    text = json.dumps(col)
    set_by_scripts = set(SET_VAR.findall(text))
    known = env_keys | {v["key"] for v in col.get("variable", [])} | set_by_scripts
    for name in set(VAR.findall(text)):
        if name.startswith(("vault:", "$")):
            continue
        if name not in known:
            errors.append(f"unresolved variable {{{{{name}}}}}")
    for src in scripts(col):
        errors += [f"collection script uses {f}" for f in FORBIDDEN_SCRIPT if f in src]
    for path, node in walk(col["item"]):
        where = " / ".join(path)
        for src in scripts(node):
            errors += [f"{where}: script uses {f}" for f in FORBIDDEN_SCRIPT if f in src]
        if "request" not in node:
            if any(h in path[0] for h in HELD) and node.get("item"):
                errors.append(f"{where}: held provider folder contains requests")
            continue
        req = node["request"]
        url = req["url"] if isinstance(req["url"], dict) else {"raw": req["url"]}
        method, raw = req["method"], url["raw"].split("?")[0]
        if method not in {"GET", "POST"} or (method == "POST" and not ALLOWED_POST.search(raw)):
            errors.append(f"{where}: {method} {raw} is not an allow-listed read or token request")
        if not any("pm.test(" in s for s in scripts(node)):
            errors.append(f"{where}: request has no assertions")
        for part in [*req.get("header", []), *req.get("body", {}).get("urlencoded", []), *url.get("query", [])]:
            if not SECRETISH.search(part["key"]):
                continue
            value = part["value"]
            # An Authorization header may wrap a reference ("ApiKey {{vault:...}}"); other secrets must be vault refs.
            ok = "{{" in value if part["key"].lower() == "authorization" else value.startswith("{{vault:")
            if not ok:
                errors.append(f"{where}: {part['key']} is not a vault reference")
    for path, node in walk(col["item"]):
        if (
            "gated" in path[-1]
            and "item" in node
            and not any("pm.execution.skipRequest()" in s and "_activation_approval_ref" in s for s in scripts(node))
        ):
            errors.append(f"{' / '.join(path)}: gated folder lacks an activation gate")
    auths = [col.get("auth")]
    for _, n in walk(col["item"]):
        auths += [n.get("auth"), n.get("request", {}).get("auth")]
    for a in auths:
        if not a or a.get("type") != "oauth2":
            continue
        for p in a["oauth2"]:
            if p["key"] in {"clientSecret", "clientId"} and not str(p["value"]).startswith("{{vault:"):
                errors.append(f"oauth2 {p['key']} is not a vault reference")
            if p["key"] in {"accessToken", "refreshToken"}:
                errors.append("oauth2 block embeds a token")
    return errors


def check_environment(env: dict[str, Any]) -> list[str]:
    errors = []
    if env.get("_postman_variable_scope") != "environment":
        errors.append(f"{env.get('name')}: not an environment export")
    for v in env["values"]:
        if v["type"] == "secret" and v["value"]:
            errors.append(f"{env['name']}: secret variable {v['key']} has a value")
        if (SECRETISH.search(v["key"]) or "access_token" in v["key"]) and v["value"]:
            errors.append(f"{env['name']}: {v['key']} must be empty")
    return errors


def check_files(collections: list[Path], environments: list[Path]) -> list[str]:
    errors: list[str] = []
    envs = [json.loads(p.read_text(encoding="utf-8")) for p in environments]
    keys = {v["key"] for e in envs for v in e["values"]}
    for e in envs:
        errors += check_environment(e)
    for p in collections:
        errors += [f"{p.name}: {e}" for e in check_collection(json.loads(p.read_text(encoding="utf-8")), keys)]
    return errors
