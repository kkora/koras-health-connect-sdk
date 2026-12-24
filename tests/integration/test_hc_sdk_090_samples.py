import re
import subprocess
import sys
from pathlib import Path

import pytest

from koras_health_connect.core.redaction import contains_sensitive_pattern

pytestmark = pytest.mark.feature("HC-SDK-090")
ROOT = Path(__file__).resolve().parents[2]
SAMPLES = sorted((ROOT / "samples").glob("*/*.py"))
SAMPLES = [s for s in SAMPLES if "reference_api" not in s.parts]
GUARD = (
    "import socket,runpy,sys\n"
    "def _deny(*a,**k): raise SystemExit('network access attempted')\n"
    "socket.socket.connect=_deny; socket.create_connection=_deny; socket.getaddrinfo=_deny\n"
    "runpy.run_path(sys.argv[1], run_name='__main__')\n"
)


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda p: p.parent.name)
def test_sample_runs_offline_with_redacted_output(sample):
    proc = subprocess.run(
        [sys.executable, "-c", GUARD, str(sample)], check=False, capture_output=True, text=True, timeout=120, cwd=ROOT
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    out = proc.stdout
    assert out.strip() and not contains_sensitive_pattern(out)
    assert "sample-tenant" not in out and "sample-user" not in out


def test_expected_outcomes_reported():
    def run(name):
        sample = next(s for s in SAMPLES if s.parent.name == name)
        cmd = [sys.executable, "-c", GUARD, str(sample)]
        return subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=120, cwd=ROOT).stdout

    offline = run("offline")
    assert "duplicates=2" in offline and "error=HC-VAL-003" in offline
    sync = run("synthetic_provider")
    assert "storage failure: status=failed" in sync and "resume: status=completed" in sync
    assert "after revocation: status=denied" in sync
    ai = run("consumer_ai_disclosure")
    assert "wrong destination: allowed=False" in ai and "after revocation: allowed=False" in ai


def test_samples_contain_no_credentials_or_personal_data():
    for f in (ROOT / "samples").rglob("*"):
        if f.is_file() and f.suffix in (".py", ".md", ".txt", ".json"):
            text = f.read_text(encoding="utf-8")
            assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text), f
            assert not re.search(r"(?i)(client_secret|api_key|password)\s*[:=]\s*['\"][^'\"]{6,}", text), f


def test_dependency_versions_declared():
    req = (ROOT / "samples" / "requirements.txt").read_text(encoding="utf-8")
    assert re.search(r"^koras-health-connect-sdk==\d+\.\d+\.\d+$", req, re.M)
