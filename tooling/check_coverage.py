"""Coverage gates (TD-08), derived from the measured baseline rather than invented.

Baseline (2026-12-24, 818 tests, Python 3.13, branch coverage): 94.15 % total; the lowest security-critical
module was synchronization/webhook.py at 90.3 %. Gates: total >= pyproject ``fail_under`` (92, baseline minus a
two-point allowance for platform-dependent branches) and every security-critical module >= 90 %.

Usage: python -m pytest --cov=koras_health_connect --cov-branch && python -m coverage json -o build/coverage.json
       python tooling/check_coverage.py [build/coverage.json]
"""

from __future__ import annotations

import fnmatch
import json
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECURITY_CRITICAL = (
    "privacy/*.py",
    "authentication/*.py",
    "connections/*.py",
    "mobile/*.py",
    "synchronization/webhook.py",
    "core/registry.py",
    "core/client.py",
)
MODULE_FLOOR = 90.0


def main() -> int:
    report = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "coverage.json"
    data = json.loads(report.read_text(encoding="utf-8"))
    total_floor = float(
        tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["coverage"]["report"]["fail_under"]
    )
    failures = []
    total = data["totals"]["percent_covered"]
    if total < total_floor:
        failures.append(f"total {total:.2f}% < {total_floor}%")
    checked = 0
    for name, info in data["files"].items():
        rel = name.replace("\\", "/").split("koras_health_connect/", 1)[-1]
        if any(fnmatch.fnmatch(rel, pattern) for pattern in SECURITY_CRITICAL):
            checked += 1
            pct = info["summary"]["percent_covered"]
            if pct < MODULE_FLOOR:
                failures.append(f"{rel} {pct:.1f}% < {MODULE_FLOOR}%")
    if checked == 0:
        failures.append("no security-critical modules found in the report")
    for f in failures:
        print("coverage gate failed:", f)
    if not failures:
        print(
            f"coverage gates passed: total {total:.2f}% (>= {total_floor}%), "
            f"{checked} security-critical modules >= {MODULE_FLOOR}%"
        )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
