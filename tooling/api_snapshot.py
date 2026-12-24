"""Write or check the public API snapshot (HC-SDK-095).

The snapshot lists every public name with its kind and, for classes, public members and model
fields. Removing or renaming any of them is a breaking change.
Usage: python tooling/api_snapshot.py [--check]
"""

from __future__ import annotations

import argparse
import inspect
import json
import sys
from pathlib import Path

import koras_health_connect as pkg

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "tests" / "compatibility" / "api_snapshot.json"


def describe() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for name in sorted(pkg.__all__):
        obj = getattr(pkg, name)
        if inspect.isclass(obj):
            entry: dict = {"kind": "class"}
            fields = getattr(obj, "model_fields", None)
            if fields:
                entry["fields"] = sorted(fields)
            entry["members"] = sorted(
                m for m in vars(obj) if not m.startswith("_") and m not in (fields or {}) and m != "model_config"
            )
            if issubclass(obj, BaseException):
                entry["members"] = []
            if hasattr(obj, "__members__"):
                entry["enum"] = sorted(obj.__members__)
                entry["members"] = []
        elif callable(obj):
            entry = {"kind": "function", "parameters": list(inspect.signature(obj).parameters)}
        else:
            entry = {"kind": "constant"}
        out[name] = entry
    return out


def removed(old: dict[str, dict], new: dict[str, dict]) -> list[str]:
    """Names, fields, members, enum values or parameters present in ``old`` but missing from ``new``."""
    problems = []
    for name, entry in old.items():
        cur = new.get(name)
        if cur is None:
            problems.append(f"{name} (removed)")
            continue
        for key in ("fields", "members", "enum", "parameters"):
            for item in entry.get(key, []):
                if item not in cur.get(key, []):
                    problems.append(f"{name}.{item} ({key})")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    current = describe()
    if args.check:
        old = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        problems = removed(old, current)
        if problems:
            print("breaking API changes:", "; ".join(problems[:50]))
            return 1
        print(f"API snapshot OK ({len(old)} names)")
        return 0
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(json.dumps(current, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"API snapshot written ({len(current)} names)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
