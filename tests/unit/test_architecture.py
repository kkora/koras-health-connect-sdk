"""Architecture conformance: dependency direction and forbidden imports (SDK-ARC-002, ADR-002)."""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "koras_health_connect"
FORBIDDEN = {
    "fastapi",
    "flask",
    "django",
    "starlette",
    "uvicorn",
    "requests",
    "httpx",
    "aiohttp",
    "urllib3",
    "sqlalchemy",
    "psycopg",
    "pymongo",
    "redis",
    "mcp",
    "openai",
    "anthropic",
    "boto3",
    "google",
    "azure",
    "fitparse",
    "fitdecode",
    "garmin_fit_sdk",
}
ALLOWED_THIRD_PARTY = {"pydantic", "pydantic_core", "defusedxml", "cryptography"}
pytestmark = pytest.mark.feature("HC-SDK-085", "HC-SDK-083")


def imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name.split(".")[0], a.name
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module.split(".")[0], node.module


def test_no_forbidden_or_undeclared_third_party_imports():
    import sys

    stdlib = set(sys.stdlib_module_names)
    for f in SRC.rglob("*.py"):
        for top, full in imports(f):
            assert top not in FORBIDDEN, (f, full)
            if top != "koras_health_connect" and top not in stdlib:
                assert top in ALLOWED_THIRD_PARTY, (f, full)


def test_cryptography_only_in_encryption_module():
    for f in SRC.rglob("*.py"):
        if any(top == "cryptography" for top, _ in imports(f)):
            assert f.name == "encryption.py", f


def test_core_layers_do_not_import_providers_or_file_importers():
    lower = ["abstractions", "models", "normalization", "privacy", "observability"]
    for layer in lower:
        for f in (SRC / layer).rglob("*.py"):
            for _, full in imports(f):
                assert not full.startswith(
                    (
                        "koras_health_connect.providers",
                        "koras_health_connect.file_import",
                        "koras_health_connect.synchronization",
                        "koras_health_connect.core.client",
                    )
                ), (f, full)


def test_contracts_layer_has_no_internal_dependencies_beyond_core_errors():
    for _, full in imports(SRC / "abstractions" / "contracts.py"):
        assert not full.startswith("koras_health_connect"), full
