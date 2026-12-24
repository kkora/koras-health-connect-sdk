"""Provider onboarding docs stay consistent with the generated feature register (HC-SDK-089)."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ONBOARD = ROOT / "docs" / "guide" / "provider-onboarding"
pytestmark = pytest.mark.feature("HC-SDK-089")


def register():
    rows = json.loads((ROOT / "planning/implementation/feature-status.json").read_text(encoding="utf-8"))["features"]
    return {r["id"]: r for r in rows}


def tracker_rows():
    text = (ONBOARD / "provider-onboarding-tracker.md").read_text(encoding="utf-8")
    summary = text.split("## Summary", 1)[1].split("##", 1)[0]
    return {
        cells[0]: cells
        for cells in ([c.strip() for c in ln.strip("|").split("|")] for ln in summary.splitlines())
        if cells and cells[0].startswith("HC-SDK-")
    }


def test_tracker_covers_exactly_the_outstanding_features_with_register_status():
    reg = register()
    outstanding = {fid for fid, r in reg.items() if r["final_status"] != "COMPLETE_LOCAL"}
    rows = tracker_rows()
    assert set(rows) == outstanding and len(rows) == 12
    for fid, cells in rows.items():
        assert cells[2].strip("*") == reg[fid]["final_status"], fid
    assert rows["HC-SDK-002"][3] == rows["HC-SDK-007"][3] == "ON_HOLD"
    assert all(cells[3] != "READY_FOR_IMPLEMENTATION" for cells in rows.values())  # nothing unblocked yet


def test_every_outstanding_feature_has_a_detailed_section():
    text = (ONBOARD / "provider-onboarding-tracker.md").read_text(encoding="utf-8")
    for fid in tracker_rows():
        section = re.search(rf"^## {fid} .*?(?=^## |\Z)", text, re.M | re.S)
        assert section, fid
        for heading in (
            "Owner actions",
            "Registration and approval",
            "Credentials and permissions",
            "Technical dependencies",
            "Implementation and testing",
            "Activation and acceptance",
            "Risks and blockers",
        ):
            assert heading in section.group(0), (fid, heading)


def test_readme_baseline_matches_the_register_and_links_the_pdf():
    reg = register()
    counts = {}
    for r in reg.values():
        counts[r["final_status"]] = counts.get(r["final_status"], 0) + 1
    readme = (ONBOARD / "README.md").read_text(encoding="utf-8")
    assert f"| {counts['COMPLETE_LOCAL']} |" in readme and f"| {counts['POLICY_HOLD']} |" in readme
    assert f"| {counts['BLOCKED_EXTERNAL_PERMISSION']} |" in readme and f"| {counts['BLOCKED_ENVIRONMENT']} |" in readme
    assert len(reg) == 95
    pdf = ONBOARD / "KORAS-Health-Connect-SDK-Provider-Account-and-API-Setup-Guide.pdf"
    assert pdf.exists() and pdf.read_bytes().startswith(b"%PDF") and pdf.name in readme
    assert "HC-SDK-012" in readme and "fit_licence_pending" in readme


def test_onboarding_docs_contain_placeholders_only():
    for f in ONBOARD.glob("*.md"):
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"(?i)(client_secret|api[_-]?key|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}", text), f


def test_fit_decision_recorded_and_fit_still_blocked():
    rows = tracker_rows()
    assert (
        rows["HC-SDK-012"][2] == "BLOCKED_EXTERNAL_PERMISSION" and rows["HC-SDK-012"][3] != "READY_FOR_IMPLEMENTATION"
    )
    licensing = (ROOT / "docs/implementation/fit-licensing.md").read_text(encoding="utf-8")
    assert "## Decision record" in licensing and "clarification from Garmin" in licensing
    assert register()["HC-SDK-012"]["final_status"] == "BLOCKED_EXTERNAL_PERMISSION"


def test_public_setup_guide_source_has_no_private_roadmap_and_keeps_holds():
    html = " ".join((ONBOARD / "setup-guide.html").read_text(encoding="utf-8").lower().split())
    for phrase in (
        "will later consume",
        "planned ai/mcp features",
        "enterprise health platform",
        "private health saas",
    ):
        assert phrase not in html, phrase
    assert "explain any planned analytics or ai/mcp use truthfully" in html  # truthful disclosure kept
    assert "strava — policy hold" in html and "oura — policy hold" in html
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", html)
