"""Release gate: the secret scanner detects credential formats and the repository has none."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("scan_secrets", ROOT / "tooling" / "scan_secrets.py")
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)

# Assembled at runtime so this file never contains a credential-shaped literal itself.
SAMPLES = {
    "private-key-block": "-----BEGIN " + "PRIVATE KEY-----",
    "aws-access-key-id": "AKIA" + "ABCDEFGHIJKLMNOP",
    "github-token": "ghp_" + "a" * 36,
    "google-api-key": "AIza" + "b" * 35,
    "jwt": "eyJ" + "c" * 12 + ".eyJ" + "d" * 12 + "." + "e" * 12,
    "credential-assignment": 'client_secret = "' + "Z" * 30 + '"',
}


@pytest.mark.parametrize(("rule", "text"), SAMPLES.items())
def test_scanner_detects_each_credential_format(rule, text):
    assert scan.RULES[rule].search(text)


def test_fake_fixture_tokens_do_not_match():
    for text in ('access_token="at-0"', "refresh_token: rt-1", "token = 'AT-SECRET'"):
        assert not any(p.search(text) for p in scan.RULES.values())


def test_repository_contains_no_credential_shaped_strings():
    assert scan.main() == 0
