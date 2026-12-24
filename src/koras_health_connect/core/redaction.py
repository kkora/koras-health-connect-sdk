"""Redaction primitives shared by errors, audit and telemetry (HC-SDK-086, HC-SDK-093).

These patterns are a defence-in-depth backstop. The primary control is that SDK code never
places secrets, identifiers or health values into messages in the first place.
"""

from __future__ import annotations

import re

REDACTED = "[REDACTED]"

_PATTERNS: tuple[re.Pattern[str], ...] = (
    # bearer / basic credentials
    re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}"),
    # key=value style secrets
    re.compile(
        r"(?i)\b(access_token|refresh_token|id_token|client_secret|api[_-]?key|password|secret|token|code_verifier|code)"
        r"(\"?\s*[:=]\s*\"?)[^\s\"&,;]+"
    ),
    # JWT-like strings
    re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\b"),
    # e-mail addresses
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    # decimal coordinate pairs (lat, lon)
    re.compile(r"-?\d{1,2}\.\d{3,}\s*,\s*-?\d{1,3}\.\d{3,}"),
    # long hex / base64 blobs that look like keys
    re.compile(r"\b[A-Fa-f0-9]{32,}\b"),
)


def redact_text(text: str, *, max_length: int = 512) -> str:
    """Return ``text`` with credential-, identity- and location-like substrings masked."""
    out = text
    for pattern in _PATTERNS:
        if pattern.groups >= 2:
            out = pattern.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", out)
        elif pattern.groups == 1:
            out = pattern.sub(lambda m: f"{m.group(1)} {REDACTED}", out)
        else:
            out = pattern.sub(REDACTED, out)
    if len(out) > max_length:
        out = out[: max_length - 3] + "..."
    return out


def contains_sensitive_pattern(text: str) -> bool:
    """True if ``text`` matches any redaction pattern (used by tests and scanners)."""
    return any(p.search(text) for p in _PATTERNS)
