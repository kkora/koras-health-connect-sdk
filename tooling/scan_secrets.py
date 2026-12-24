"""Scan for credential-shaped strings (release gate; complements hosted secret scanning).

Usage:
  python tooling/scan_secrets.py            # tracked + untracked, non-ignored files of the working tree
  python tooling/scan_secrets.py DIR [...]  # every file under the given directories (e.g. an unpacked sdist)

Exit 1 on any finding; output is file:line and rule, never the matched value. Every file is scanned: text is
decoded by BOM (UTF-8/16/32) or as Latin-1, so ASCII credential patterns match in any encoding and binary files
cannot be skipped by failing to decode. Test fixtures use short, obviously fake values ("at-0", "rt-1").
"""

from __future__ import annotations

import codecs
import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_KEY_NAMES = (
    r"(?:client_secret|api_key|apikey|access_token|refresh_token|password|passwd|secret_key|private_key|auth_token)"
)
RULES: dict[str, re.Pattern[str]] = {
    "private-key-block": re.compile(
        r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP |ENCRYPTED )?PRIVATE KEY(?: BLOCK)?-----"
    ),
    "aws-access-key-id": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "github-token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{60,}\b"),
    "slack-token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    "google-api-key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "stripe-key": re.compile(r"\b(?:sk|rk)_(?:live|test)_[0-9A-Za-z]{20,}\b"),
    "anthropic-or-openai-key": re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{32,}\b"),
    "jwt": re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    # Any (optionally prefixed, e.g. PROVIDER_CLIENT_SECRET) credential name, quoted or not, JSON or env style,
    # followed by a long random-looking value.
    "credential-assignment": re.compile(
        rf"(?i)(?<![A-Za-z0-9])(?:[A-Za-z0-9]+_)*{_KEY_NAMES}[\"']?\s*[:=]\s*[\"']?"
        r"(?![A-Za-z0-9+/_=.~-]*\()"  # not a code expression such as refresh_token.get_secret_value()
        r"[A-Za-z0-9+/_=.~-]{24,}"
    ),
}
SKIP_DIRS = {
    ".git",
    ".venv",
    "build",
    "dist",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}
_BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32-le"),
    (codecs.BOM_UTF32_BE, "utf-32-be"),
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"),
)


def decode(data: bytes) -> str:
    for bom, enc in _BOMS:
        if data.startswith(bom):
            return data[len(bom) :].decode(enc, errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")  # total: every byte maps, so nothing is ever skipped


def _walk(base: Path, *, skip: frozenset[str] | set[str] = SKIP_DIRS) -> list[Path]:
    return [p for p in base.rglob("*") if p.is_file() and not skip & set(p.relative_to(base).parts)]


def working_tree_files() -> list[Path]:
    """Tracked and untracked, non-ignored files; outside a git checkout, every file under the root."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        ).stdout.decode()
    except (OSError, subprocess.CalledProcessError):
        return _walk(ROOT)
    files = [ROOT / p for p in out.split("\0") if p]
    return [p for p in files if p.is_file()] or _walk(ROOT)


def scan(paths: Iterable[Path], base: Path) -> list[str]:
    findings = []
    for path in paths:
        rel = path.relative_to(base).as_posix()
        try:
            data = path.read_bytes()
        except OSError:
            findings.append(f"{rel}:0: unreadable")  # fail closed
            continue
        hit: set[str] = set()
        for n, line in enumerate(decode(data).splitlines(), 1):
            for rule, pattern in RULES.items():
                if pattern.search(line):
                    hit.add(rule)
                    findings.append(f"{rel}:{n}: {rule}")
        if b"\0" in data:  # BOM-less UTF-16/32: rescan with NULs removed so ASCII patterns line up
            stripped = data.replace(b"\0", b"").decode("latin-1")
            findings.extend(
                f"{rel}:?: {rule} (wide-encoding view)"
                for rule, pattern in RULES.items()
                if rule not in hit and pattern.search(stripped)
            )
    return findings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    findings: list[str] = []
    if args:
        for d in map(Path, args):
            if not d.is_dir():
                print(f"secret scan: not a directory: {d}")
                return 2  # fail closed: a mistyped path must not report "0 findings"
            findings += scan(_walk(d, skip=frozenset()), d)  # artifacts: scan every member, no skips
    else:
        findings = scan(working_tree_files(), ROOT)
    for f in findings:
        print("possible secret:", f)
    print(f"secret scan: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
