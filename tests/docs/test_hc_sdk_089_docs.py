import re
from pathlib import Path

import pytest

import koras_health_connect as pkg

pytestmark = pytest.mark.feature("HC-SDK-089")
ROOT = Path(__file__).resolve().parents[2]
GUIDE = ROOT / "docs" / "guide"


def md_files():
    return [p for p in ROOT.rglob("*.md") if ".venv" not in p.parts and "node_modules" not in p.parts]


def test_all_local_links_resolve():
    missing = []
    for f in md_files():
        for target in re.findall(r"\]\(([^)]+)\)", f.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            local = target.split("#", 1)[0]
            if local and not (f.parent / local).exists():
                missing.append((str(f.relative_to(ROOT)), local))
    assert missing == []


def test_every_public_name_documented_in_api_reference():
    text = (GUIDE / "api-reference.md").read_text(encoding="utf-8")
    assert all(f"`{name}`" in text for name in pkg.__all__)


def test_api_reference_is_current():
    import subprocess
    import sys

    before = (GUIDE / "api-reference.md").read_text(encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "tooling" / "gen_api_reference.py")], check=True)
    assert (GUIDE / "api-reference.md").read_text(encoding="utf-8") == before


def test_getting_started_code_runs_offline():
    text = (GUIDE / "getting-started.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)```", text, re.S)
    assert len(blocks) >= 5
    namespace: dict = {}
    exec(compile("\n".join(blocks), "getting-started.md", "exec"), namespace)


def test_provider_status_labels_and_no_overclaims():
    providers = (GUIDE / "providers.md").read_text(encoding="utf-8")
    for fid, label in [
        ("HC-SDK-002", "Policy hold"),
        ("HC-SDK-007", "Policy hold"),
        ("HC-SDK-001", "Blocked — external permission"),
        ("HC-SDK-003", "Blocked — external permission"),
        ("HC-SDK-010", "Blocked — environment"),
    ]:
        assert re.search(rf"\| {fid} \|[^\n]*{label}", providers)
    allguide = " ".join(p.read_text(encoding="utf-8").lower() for p in GUIDE.glob("*.md"))
    for phrase in ("hipaa compliant", "gdpr compliant", "certified", "diagnos", "officially supported by"):
        assert phrase not in allguide.replace("no medical diagnosis", "").replace("no regulatory compliance", "")


def test_guide_index_covers_every_guide_page():
    index = (GUIDE / "README.md").read_text(encoding="utf-8")
    for page in GUIDE.glob("*.md"):
        if page.name != "README.md":
            assert f"({page.name})" in index, page.name
