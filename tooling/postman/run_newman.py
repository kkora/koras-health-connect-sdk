"""Run the Postman scenario against a freshly started local reference API (HC-SDK-090).

Usage: python tooling/postman/run_newman.py [--newman "npx --yes newman@6.2.3"]

The server binds to 127.0.0.1 on a free port with a random development key generated for this run only; the
key is passed to Newman on the command line and never written to disk. Reports go to build/postman/
(JUnit XML and Newman's JSON summary). The exit code is Newman's.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shlex
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POSTMAN = ROOT / "samples" / "reference_api" / "postman"
REPORTS = ROOT / "build" / "postman"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_ready(url: str, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:  # noqa: S310 - loopback URL built above
                if resp.status == 200:
                    return
        except OSError:
            time.sleep(0.2)
    raise SystemExit("reference API did not become ready")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--newman", default="npx --yes newman@6.2.3")
    args = parser.parse_args()
    port, key = free_port(), "run-" + secrets.token_urlsafe(24)
    env = {
        **os.environ,
        "KHC_REF_API_KEYS": f"{key}:tenant-postman",
        "KHC_REF_API_HOST": "127.0.0.1",
        "KHC_REF_API_PORT": str(port),
        "PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "src"), os.environ.get("PYTHONPATH", "")]),
    }
    server = subprocess.Popen(
        [sys.executable, "-m", "samples.reference_api"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,  # the server prints the development key; keep it out of logs
        stderr=subprocess.DEVNULL,  # never an unread pipe that could stall the server
    )
    try:
        base = f"http://127.0.0.1:{port}"
        wait_ready(base + "/health")
        REPORTS.mkdir(parents=True, exist_ok=True)
        cmd = [
            *shlex.split(args.newman, posix=os.name != "nt"),
            "run",
            str(POSTMAN / "koras-reference-api.postman_collection.json"),
            "-e",
            str(POSTMAN / "koras-reference-api.postman_environment.json"),
            "--env-var",
            f"baseUrl={base}",
            "--env-var",
            f"apiKey={key}",
            "--working-dir",
            str(POSTMAN),
            "--bail",
            "--reporters",
            "cli,junit,json",
            "--reporter-junit-export",
            str(REPORTS / "newman-junit.xml"),
            "--reporter-json-export",
            str(REPORTS / "newman-summary.json"),
        ]
        code = subprocess.call(cmd, cwd=ROOT, shell=os.name == "nt")
        summary = REPORTS / "newman-summary.json"
        if summary.exists():
            data = json.loads(summary.read_text(encoding="utf-8"))
            text = summary.read_text(encoding="utf-8")
            if key in text:  # never keep the run key in a report
                summary.write_text(text.replace(key, "***"), encoding="utf-8")
            stats = data["run"]["stats"]
            print(
                "newman: requests {r[total]} failed {r[failed]}; assertions {a[total]} failed {a[failed]}".format(
                    r=stats["requests"], a=stats["assertions"]
                )
            )
        junit = REPORTS / "newman-junit.xml"
        if junit.exists() and key in junit.read_text(encoding="utf-8"):
            junit.write_text(junit.read_text(encoding="utf-8").replace(key, "***"), encoding="utf-8")
        return code
    finally:
        for report in (REPORTS / "newman-summary.json", REPORTS / "newman-junit.xml"):  # redact even on early exit
            if report.exists() and key in (text := report.read_text(encoding="utf-8")):
                report.write_text(text.replace(key, "***"), encoding="utf-8")
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    raise SystemExit(main())
