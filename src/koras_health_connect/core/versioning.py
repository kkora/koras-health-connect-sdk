"""SDK versioning and compatibility policy (HC-SDK-091).

Three independent version numbers:
- package version (``__version__``): Semantic Versioning 2.0 of the distribution;
- canonical schema version (``SCHEMA_VERSION``): data contract compatibility (ADR-003);
- adapter contract version (``ADAPTER_CONTRACT_VERSION``): MAJOR.MINOR of the adapter protocol.

Compatibility rules are implemented here so they are testable rather than only documented.
Registry publication is a separate, owner-gated step; nothing in this module releases anything.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from koras_health_connect._version import __version__
from koras_health_connect.abstractions.contracts import ADAPTER_CONTRACT_VERSION, SCHEMA_VERSION

_SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?$")


class SemVer(NamedTuple):
    major: int
    minor: int
    patch: int
    prerelease: str | None = None

    @classmethod
    def parse(cls, text: str) -> SemVer:
        m = _SEMVER.match(text)
        if not m:
            raise ValueError(f"not a semantic version: {text!r}")
        return cls(int(m[1]), int(m[2]), int(m[3]), m[4])


class ChangeKind(NamedTuple):
    breaking: bool
    additive: bool


def required_bump(previous: str, change: ChangeKind) -> str:
    """Minimum next version for a change (pre-1.0: breaking changes bump MINOR)."""
    v = SemVer.parse(previous)
    if change.breaking:
        return f"{v.major + 1}.0.0" if v.major >= 1 else f"0.{v.minor + 1}.0"
    if change.additive:
        return f"{v.major}.{v.minor + 1}.0"
    return f"{v.major}.{v.minor}.{v.patch + 1}"


def is_contract_compatible(declared: str, supported: str = ADAPTER_CONTRACT_VERSION) -> bool:
    """An adapter built for ``declared`` works with an SDK supporting ``supported`` when majors
    match and the adapter's minor is not newer than the SDK's."""
    try:
        d_major, d_minor = (int(x) for x in declared.split("."))
        s_major, s_minor = (int(x) for x in supported.split("."))
    except ValueError:
        return False
    return d_major == s_major and d_minor <= s_minor


def is_schema_readable(data_version: str, supported: str = SCHEMA_VERSION) -> bool:
    """Records written with ``data_version`` can be read when the major matches and the minor is
    not newer than the SDK's schema (newer minors may contain fields this SDK would reject)."""
    try:
        d, s = SemVer.parse(data_version), SemVer.parse(supported)
    except ValueError:
        return False
    return d.major == s.major and d.minor <= s.minor


def version_info() -> dict[str, str]:
    return {
        "package": __version__,
        "schema": SCHEMA_VERSION,
        "adapter_contract": ADAPTER_CONTRACT_VERSION,
    }


__all__ = [
    "ADAPTER_CONTRACT_VERSION",
    "SCHEMA_VERSION",
    "ChangeKind",
    "SemVer",
    "__version__",
    "is_contract_compatible",
    "is_schema_readable",
    "required_bump",
    "version_info",
]
