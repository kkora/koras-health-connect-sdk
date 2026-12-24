"""Redaction primitives shared by errors, audit and telemetry (HC-SDK-086, HC-SDK-093).

These patterns are a defence-in-depth backstop. The primary control is that SDK code never
places secrets, identifiers or health values into messages in the first place.

Input is truncated to a bounded working size *before* any pattern runs, so redaction cost is
bounded regardless of input length. The cut is made at a whitespace boundary where possible and
the trailing partial token is dropped, so a secret split by truncation is not left exposed.
"""

from __future__ import annotations

import re

REDACTED = "[REDACTED]"
_WORKING_LIMIT = 4096

# Key-name pattern used to find secrets; not itself a credential.
_SENSITIVE_KEY_NAMES = (
    r"access[_-]?token|refresh[_-]?token|id[_-]?token|client[_-]?secret|secret[_-]?access[_-]?key|"
    r"private[_-]?key|api[_-]?key|authorization|password|passwd|secret|token|code[_-]?verifier|code|signature"
)

# (pattern, replacement) pairs. Replacements keep the key name so the message stays useful.
_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    # bearer / basic credentials
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"), rf"\1 {REDACTED}"),
    # key = quoted value: fail closed through the matching quote or end of input (escapes, newlines, other quote style)
    (
        re.compile(
            rf"(?i)(?<![A-Za-z0-9])((?:[A-Za-z0-9]+[_-]){{0,4}}(?:{_SENSITIVE_KEY_NAMES})[\"']?\s*[:=]\s*)"
            r"(?:\"(?:\\.|[^\"\\])*(?:\"|$)|'(?:\\.|[^'\\])*(?:'|$))"
        ),
        rf"\1'{REDACTED}'",
    ),
    # key = unquoted value
    (
        re.compile(
            rf"(?i)(?<![A-Za-z0-9])((?:[A-Za-z0-9]+[_-]){{0,4}}(?:{_SENSITIVE_KEY_NAMES})[\"']?\s*[:=]\s*)[^\s\"'&,;}}\]]+"
        ),
        rf"\1{REDACTED}",
    ),
    # JWT-like strings
    (re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\b"), REDACTED),
    # e-mail addresses (bounded local part and domain)
    (
        re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]{1,256}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,8}"),
        REDACTED,
    ),
    # decimal coordinate pairs (lat, lon)
    (re.compile(r"-?\d{1,3}\.\d{3,}\s*,\s*-?\d{1,3}\.\d{3,}"), REDACTED),
    # long hex blobs that look like keys
    (re.compile(r"\b[A-Fa-f0-9]{32,}\b"), REDACTED),
)


def _bound(text: str) -> str:
    if len(text) <= _WORKING_LIMIT:
        return text
    cut = text[:_WORKING_LIMIT]
    boundary = max(cut.rfind(" "), cut.rfind("\n"), cut.rfind("\t"))
    # drop the trailing partial token so a truncated secret is not left half-visible
    return (cut[:boundary] if boundary > 0 else "") + " [TRUNCATED]"


def redact_text(text: str, *, max_length: int = 512) -> str:
    """Return ``text`` with credential-, identity- and location-like substrings masked."""
    out = _bound(text)
    for pattern, replacement in _RULES:
        out = pattern.sub(replacement, out)
    if len(out) > max_length:
        out = out[: max_length - 3] + "..."
    return out


def contains_sensitive_pattern(text: str) -> bool:
    """True if ``text`` matches any redaction pattern (used by tests and scanners)."""
    bounded = _bound(text)
    return any(p.search(bounded) for p, _ in _RULES)
