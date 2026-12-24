import tomllib
from pathlib import Path

import pytest

from koras_health_connect import __version__
from koras_health_connect.core.versioning import (
    ChangeKind,
    SemVer,
    is_contract_compatible,
    is_schema_readable,
    required_bump,
    version_info,
)

pytestmark = pytest.mark.feature("HC-SDK-091")
ROOT = Path(__file__).resolve().parents[2]


def test_package_version_is_semver_and_single_sourced():
    SemVer.parse(__version__)
    py = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "version" in py["project"]["dynamic"]
    assert py["tool"]["hatch"]["version"]["path"] == "src/koras_health_connect/_version.py"


@pytest.mark.parametrize(
    ("prev", "change", "nxt"),
    [
        ("0.1.0", ChangeKind(True, False), "0.2.0"),
        ("1.4.2", ChangeKind(True, False), "2.0.0"),
        ("1.4.2", ChangeKind(False, True), "1.5.0"),
        ("1.4.2", ChangeKind(False, False), "1.4.3"),
    ],
)
def test_breaking_change_rules(prev, change, nxt):
    assert required_bump(prev, change) == nxt


@pytest.mark.parametrize(
    ("declared", "ok"), [("1.0", True), ("1.1", False), ("2.0", False), ("0.9", False), ("x", False)]
)
def test_contract_compatibility(declared, ok):
    assert is_contract_compatible(declared, "1.0") is ok


@pytest.mark.parametrize(
    ("data", "ok"), [("1.0.0", True), ("1.0.7", True), ("1.1.0", False), ("2.0.0", False), ("bad", False)]
)
def test_schema_readability(data, ok):
    assert is_schema_readable(data, "1.0.0") is ok


def test_version_boundaries_explicit_and_invalid_semver_rejected():
    info = version_info()
    assert set(info) == {"package", "schema", "adapter_contract"} and info["package"] == __version__
    with pytest.raises(ValueError):
        SemVer.parse("1.0")
    assert SemVer.parse("1.2.3-rc.1").prerelease == "rc.1"


def test_versioning_policy_documented_without_implicit_release():
    text = (ROOT / "docs" / "guide" / "versioning.md").read_text(encoding="utf-8")
    for phrase in ("Semantic Versioning", "schema version", "adapter contract", "not published"):
        assert phrase.lower() in text.lower()
