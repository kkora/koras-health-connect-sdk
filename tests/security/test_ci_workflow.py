"""Release gate: CI is read-only, never publishes, and pins every action to an immutable commit SHA."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


def test_every_action_is_pinned_to_a_full_commit_sha():
    uses = [m for f in WORKFLOWS for m in re.findall(r"uses:\s*([^\s#]+)", f.read_text(encoding="utf-8"))]
    assert uses
    unpinned = [u for u in uses if not re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", u)]
    assert unpinned == []


def test_workflows_are_read_only_and_never_publish():
    for f in WORKFLOWS:
        text = f.read_text(encoding="utf-8")
        assert re.search(r"^permissions:\s*\n\s+contents: read\s*$", text, re.M), f
        assert not re.search(
            r"(?i)twine upload|pypa/gh-action-pypi-publish|npm publish|gh release create|git push", text
        )
        assert "${{ secrets." not in text  # no credentials are used by CI
