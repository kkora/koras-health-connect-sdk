"""Scan tracked files for credential-shaped strings (release gate; complements hosted secret scanning).

Usage: python tooling/scan_secrets.py   (exit 1 on any finding; prints file:line and rule, never the match)

Rules cover well-known credential formats plus private-key blocks and credential-like assignments with long
random values. Test fixtures use short, obviously fake values ("at-0", "rt-1"), which do not match.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES: dict[str, re.Pattern[str]] = {
    "private-key-block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----"),
    "aws-access-key-id": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "github-token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{60,}\b"),
    "slack-token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    "google-api-key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "stripe-key": re.compile(r"\b(?:sk|rk)_(?:live|test)_[0-9A-Za-z]{20,}\b"),
    "anthropic-or-openai-key": re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{32,}\b"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    "credential-assignment": re.compile(
        r"(?i)\b(?:client_secret|api_key|apikey|access_token|refresh_token|password|secret_key)\b\s*[:=]\s*"
        r"[\"'][A-Za-z0-9+/_=-]{24,}[\"']"
    ),
}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".fit", ".pdf", ".zip", ".whl", ".gz"}


SKIP_DIRS = {".git", ".venv", "build", "dist", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache"}


def tracked_files() -> list[Path]:
    """Git-tracked files; outside a git checkout (e.g. an unpacked sdist), every file under the root."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout.decode()
    except (OSError, subprocess.CalledProcessError):
        return [p for p in ROOT.rglob("*") if p.is_file() and not SKIP_DIRS & set(p.relative_to(ROOT).parts)]
    files = [ROOT / p for p in out.split("\0") if p]
    if not files:  # inside some other repository that does not track this tree
        return [p for p in ROOT.rglob("*") if p.is_file() and not SKIP_DIRS & set(p.relative_to(ROOT).parts)]
    return files


def main() -> int:
    findings = []
    for path in tracked_files():
        if path.suffix.lower() in SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for rule, pattern in RULES.items():
                if pattern.search(line):
                    findings.append(f"{path.relative_to(ROOT).as_posix()}:{n}: {rule}")
    for f in findings:
        print("possible secret:", f)
    print(f"secret scan: {len(findings)} finding(s) in tracked files")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
