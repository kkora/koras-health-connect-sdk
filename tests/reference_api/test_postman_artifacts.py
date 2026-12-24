"""HC-SDK-090: generated OpenAPI/Postman artifacts are current, synthetic and traceable."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("fastapi")

ROOT = Path(__file__).resolve().parents[2]
POSTMAN = ROOT / "samples" / "reference_api" / "postman"
pytestmark = pytest.mark.feature("HC-SDK-090")


def test_generated_artifacts_are_current():
    r = subprocess.run(
        [sys.executable, str(ROOT / "tooling" / "postman" / "build_collection.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr


def test_collection_is_postman_v21_and_every_request_is_tested_and_traced():
    col = json.loads((POSTMAN / "koras-reference-api.postman_collection.json").read_text(encoding="utf-8"))
    assert col["info"]["schema"].endswith("/v2.1.0/collection.json")
    features = {
        f["id"] for f in json.loads((ROOT / "planning" / "features.json").read_text(encoding="utf-8"))["records"]
    }
    items = col["item"][0]["item"]
    assert len(items) >= 15
    for item in items:
        assert item["request"]["url"]["raw"].startswith("{{baseUrl}}")
        traced = item["request"]["description"].removeprefix("Features: ").split(", ")
        assert traced and set(traced) <= features
        script = "\n".join(item["event"][0]["script"]["exec"])
        assert "pm.test(" in script and "to.have.status" in script


def test_environment_ships_placeholders_only_and_targets_loopback():
    env = json.loads((POSTMAN / "koras-reference-api.postman_environment.json").read_text(encoding="utf-8"))
    values = {v["key"]: v["value"] for v in env["values"]}
    assert values["baseUrl"].startswith("http://127.0.0.1:")
    assert values["apiKey"].startswith("paste-")  # no key is ever committed
    fixture = (POSTMAN / "fixtures" / "synthetic-run.gpx").read_bytes()
    assert b"<gpx" in fixture and b'creator="koras-synthetic"' in fixture  # generated, not a real route
