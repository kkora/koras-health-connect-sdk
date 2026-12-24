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
MORE_ASSIGNMENTS = [
    '{"client_secret": "' + "Y" * 30 + '"}',  # JSON
    "PROVIDER_CLIENT_SECRET=" + "X" * 30,  # prefixed env var, unquoted
    "api_key: " + "W" * 30,  # YAML, unquoted
    "-----BEGIN ENCRYPTED " + "PRIVATE KEY-----",
]


@pytest.mark.parametrize(("rule", "text"), SAMPLES.items())
def test_scanner_detects_each_credential_format(rule, text):
    assert scan.RULES[rule].search(text)


@pytest.mark.parametrize("text", MORE_ASSIGNMENTS)
def test_scanner_detects_other_assignment_forms(text):
    assert any(p.search(text) for p in scan.RULES.values())


def test_non_utf8_files_are_scanned_not_skipped(tmp_path):
    (tmp_path / "utf16.txt").write_bytes(("token AKIA" + "ABCDEFGHIJKLMNOP").encode("utf-16"))
    (tmp_path / "binary.bin").write_bytes(b"\x80\x81\x00garbage AKIA" + b"QRSTUVWXYZABCDEF" + b"\x80\x81")
    assert len(scan.scan([tmp_path / "utf16.txt", tmp_path / "binary.bin"], tmp_path)) == 2
    assert scan.main([str(tmp_path)]) == 1


def test_fake_fixture_tokens_do_not_match():
    for text in ('access_token="at-0"', "refresh_token: rt-1", "token = 'AT-SECRET'"):
        assert not any(p.search(text) for p in scan.RULES.values())


def test_repository_contains_no_credential_shaped_strings():
    assert scan.main([]) == 0


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be", "utf-32-le"])
def test_bomless_wide_encodings_are_scanned(tmp_path, encoding):
    (tmp_path / "wide.txt").write_bytes(("x AKIA" + "ABCDEFGHIJKLMNOP").encode(encoding))
    assert scan.scan([tmp_path / "wide.txt"], tmp_path)


def test_missing_directory_fails_closed_and_artifact_dirs_are_scanned_fully(tmp_path):
    assert scan.main([str(tmp_path / "does-not-exist")]) == 2
    hidden = tmp_path / "pkg-1.0" / "build"
    hidden.mkdir(parents=True)
    (hidden / "leak.py").write_text("x = 'AKIA" + "ABCDEFGHIJKLMNOP'\n", encoding="utf-8")
    assert scan.main([str(tmp_path)]) == 1  # SKIP_DIRS only applies to the working tree
