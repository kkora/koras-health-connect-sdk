"""Run the onboarding collections against a synthetic loopback mock with Newman (HC-SDK-090). Local only.

Usage: python tooling/provider_onboarding/run_mock.py [--newman "npx --yes newman@6.2.3"]

No provider is contacted. A copy of each collection is rewritten for the run: provider base URLs and token URLs
point to 127.0.0.1, OAuth helpers become a synthetic bearer token, and vault references become synthetic
placeholders. Responses are generated here from documented shapes and contain no real data.

Scenarios:
  normal     every request; gated folders must be skipped (no approval reference set)
  approved   gated folders run with a synthetic approval reference
  ratelimit  every data endpoint answers 429; only "HTTP status is ..." assertions may fail
The private Garmin Personal collection is included when private/postman/out/ holds it.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "samples" / "provider_onboarding" / "postman"
PRIVATE = ROOT / "private" / "postman" / "out"
REPORTS = ROOT / "build" / "provider-onboarding" / "mock-run"

UNION = {
    "steps": "steps",
    "distance": "distance",
    "heart-rate": "heartRate",
    "exercise": "exercise",
    "sleep": "sleep",
    "daily-resting-heart-rate": "dailyRestingHeartRate",
    "daily-heart-rate-variability": "dailyHeartRateVariability",
    "daily-vo2-max": "dailyVo2Max",
}
MODE = {"value": "normal"}


def _jwt(lifetime_s: int) -> str:
    def seg(o: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(o).encode()).rstrip(b"=").decode()

    return f"{seg({'alg': 'none'})}.{seg({'exp': int(time.time()) + lifetime_s, 'sub': 'synthetic'})}.c2ln"


def _gerr(code: int, status: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": "synthetic", "status": status}}


class Mock(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:  # keep the console quiet
        return

    def _send(self, code: int, body: Any, ctype: str = "application/json") -> None:
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if code == 429:
            self.send_header("Retry-After", "30")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.route()

    def do_GET(self) -> None:
        self.route()

    def route(self) -> None:
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        path, authed = u.path, bool(self.headers.get("Authorization"))
        if path == "/google/token":
            return self._send(200, {"access_token": "at-0", "expires_in": 3599, "token_type": "Bearer"})
        if path == "/google/revoke":
            return self._send(200, {})
        if path.endswith("/personal-api-key/token"):
            if not (self.headers.get("Authorization") or "").startswith("ApiKey "):
                return self._send(401, {"message": "synthetic"})
            return self._send(200, _jwt(86000), "text/plain")
        if path.startswith("/v4/"):
            return self.google(path, q, authed)
        if not authed:
            return self._send(401, {"message": "synthetic"})
        if MODE["value"] == "ratelimit":
            return self._send(429, {"message": "synthetic"})
        if "2099" in u.query:
            return self._send(200, [])
        if path.endswith("/user/id"):
            return self._send(200, {"userId": "synthetic-user"})
        if path.endswith("/user/permissions"):
            return self._send(200, ["HEALTH_EXPORT"])
        if path.endswith("/user/profile/basic"):
            return self._send(200, {"user_id": 1, "email": "synthetic@example.invalid"})
        if path.startswith("/developer/v2/") and path.count("/") >= 3 and "measurement" not in path:
            nxt = None if q.get("nextToken") else "n2"
            return self._send(200, {"records": [{"id": "r1"}], "next_token": nxt})
        if "activitylist-service" in path:
            return self._send(200, [{"activityId": 1}] * int(q.get("limit", "20")))
        return self._send(200, {})

    def google(self, path: str, q: dict[str, str], authed: bool) -> None:
        if not authed:
            return self._send(401, _gerr(401, "UNAUTHENTICATED"))
        if MODE["value"] == "ratelimit":
            return self._send(429, _gerr(429, "RESOURCE_EXHAUSTED"))
        if path.endswith("/identity"):
            return self._send(200, {"name": "users/me/identity", "healthUserId": "synthetic"})
        if path.endswith("/profile"):
            return self._send(200, {"name": "users/me/profile"})
        m = re.search(r"/dataTypes/([a-z0-9-]+)/dataPoints(:[a-zA-Z]+)?$", path)
        if not m:
            return self._send(404, _gerr(404, "NOT_FOUND"))
        if m.group(2) in (":rollUp", ":dailyRollUp"):
            return self._send(200, {"rollupDataPoints": [{"startTime": "2026-12-01T00:00:00Z"}]})
        filt, token = q.get("filter", ""), q.get("pageToken")
        if ">>>" in filt:
            return self._send(400, _gerr(400, "INVALID_ARGUMENT"))
        if token and token != "p2":  # noqa: S105 - synthetic page token
            return self._send(400, _gerr(400, "INVALID_ARGUMENT"))
        if "2099" in filt:
            return self._send(200, {})
        union = UNION.get(m.group(1), "steps")
        point = {"name": "dp-1", "dataSource": {"platform": "FITBIT_WEB_API"}, union: {}}
        return self._send(200, {"dataPoints": [point], **({} if token else {"nextPageToken": "p2"})})


def rewrite(col: dict[str, Any], base: str) -> dict[str, Any]:
    text = json.dumps(col)
    text = re.sub(r"\{\{vault:[a-z0-9-]+\}\}", "synthetic-placeholder", text)
    doc = json.loads(text)

    def fix_auth(node: dict[str, Any]) -> None:
        if node.get("auth", {}).get("type") == "oauth2":
            node["auth"] = {"type": "bearer", "bearer": [{"key": "token", "value": "at-0", "type": "string"}]}
        for child in node.get("item", []):
            fix_auth(child)
            if "request" in child and child["request"].get("auth", {}).get("type") == "oauth2":
                fix_auth(child["request"])

    fix_auth(doc)
    return doc


def env_for(base: str, mode: str, env_file: Path) -> dict[str, Any]:
    env = json.loads(env_file.read_text(encoding="utf-8"))
    for v in env["values"]:
        k = v["key"]
        if k == "google_health_base_url":
            v["value"] = base
        elif k == "google_oauth_token_url":
            v["value"] = base + "/google/token"
        elif k == "google_oauth_revoke_url":
            v["value"] = base + "/google/revoke"
        elif k.endswith("_base_url"):
            v["value"] = base + ("/developer" if k.startswith("whoop") else "")
        elif k.endswith("_activation_approval_ref") and mode == "approved":
            v["value"] = "APPROVAL-SYNTHETIC-RUN"
    return env


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--newman", default="npx --yes newman@6.2.3")
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Mock)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    REPORTS.mkdir(parents=True, exist_ok=True)

    cols = sorted(OUT.glob("*.postman_collection.json"))
    env_file = OUT / "koras-provider-onboarding.template.postman_environment.json"
    if (PRIVATE / "PRIVATE-garmin-personal.postman_collection.json").exists():
        cols.append(PRIVATE / "PRIVATE-garmin-personal.postman_collection.json")
        env_file = PRIVATE / "koras-private-development.postman_environment.json"
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for mode in ("normal", "approved", "ratelimit"):
            MODE["value"] = mode
            for col_path in cols:
                c = Path(tmp) / col_path.name
                e = Path(tmp) / f"env-{mode}.json"
                c.write_text(json.dumps(rewrite(json.loads(col_path.read_text(encoding="utf-8")), base)), "utf-8")
                e.write_text(json.dumps(env_for(base, mode, env_file)), "utf-8")
                report = REPORTS / f"{col_path.stem}.{mode}.json"
                cmd = [
                    *shlex.split(args.newman, posix=True),
                    "run",
                    str(c),
                    "-e",
                    str(e),
                    "--reporters",
                    "cli,json",
                    "--reporter-json-export",
                    str(report),
                    "--reporter-cli-no-summary",
                ]
                subprocess.run(cmd, capture_output=True, text=True, shell=sys.platform == "win32", check=False)
                run = json.loads(report.read_text(encoding="utf-8"))["run"]
                failed = [f["error"]["test"] for f in run["failures"] if f["error"].get("test")]
                other = [f["error"]["message"] for f in run["failures"] if not f["error"].get("test")]
                executed = len(run["executions"])
                asserts = run["stats"]["assertions"]
                bad = [t for t in failed if not t.startswith("HTTP status is")] if mode == "ratelimit" else failed
                status = "ok" if not bad and not other else "FAIL"
                failures += status == "FAIL"
                print(
                    f"{mode:9} {col_path.stem:58} requests={executed:3} assertions={asserts['total']:3} "
                    f"failed={asserts['failed']:3} {status}"
                )
                for t in bad + other:
                    print("    -", t)
    server.shutdown()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
