"""Run the preserved planning-baseline validator against the original baseline commit.

The original ``planning/validate_plan.py`` asserts planning-only facts (for example that no
``src/`` tree exists and every feature is NOT_STARTED). Those facts are true of the baseline
commit, not of the implementation branch, so this harness exports the baseline commit into a
temporary directory and runs the unmodified validator there.

Two portability defects in the original validator are recorded in
``docs/implementation/baseline-evidence.md``:

1. ``Path.read_text()`` uses the platform locale (cp1252 on Windows) for UTF-8 files.
   Neutralized by running with ``PYTHONUTF8=1``. The validator source is not changed.
2. The document-register check compares ``str(Path)`` (``\\`` separators on Windows) with
   POSIX paths, and the pre-existing ``LICENSE`` (added in the initial commit, before the
   planning package) is not in the register. Reported as a separate, explicitly labelled
   "portability-neutralized" run in which only those two expressions are adjusted in a
   temporary copy.

The missing ``LICENSE`` row was a real omission and is now in ``docs/governance/document-register.md``. The
"corrected register" run adds that one row, taken from the current register, to the exported baseline and runs the
validator unchanged. It must pass wherever paths use ``/``.

Usage: ``python tooling/validate_baseline.py [--commit d16e931]``. Exit code 0 only when the
portability-neutralized run and, except on Windows, the corrected-register run pass all checks.
"""

from __future__ import annotations

import argparse
import io
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE_COMMIT = "d16e931"

_REG_ORIG = "registered={str((ROOT/'docs/governance'/path).resolve().relative_to(ROOT.resolve())) for path in paths}"
_REG_FIX = (
    "registered={((ROOT/'docs/governance'/path).resolve().relative_to(ROOT.resolve())).as_posix() for path in paths}"
)
_ACT_ORIG = "actual={x.relative_to(ROOT).as_posix() for x in ROOT.rglob('*') if x.is_file()}"
_ACT_FIX = "actual={x.relative_to(ROOT).as_posix() for x in ROOT.rglob('*') if x.is_file() and x.name!='LICENSE'}"

REGISTER = Path("docs/governance/document-register.md")
LICENSE_LINK = "](../../LICENSE)"


def _export(commit: str, dest: Path) -> None:
    data = subprocess.run(["git", "archive", "--format=tar", commit], cwd=ROOT, check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(dest, filter="data")


def _run(validator: Path, cwd: Path) -> tuple[int, str]:
    env = dict(os.environ, PYTHONUTF8="1")
    proc = subprocess.run(
        [sys.executable, str(validator)], check=False, cwd=cwd, env=env, capture_output=True, text=True
    )
    tail = (proc.stdout + proc.stderr).strip().splitlines()
    return proc.returncode, tail[-1] if tail else ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--commit", default=BASELINE_COMMIT)
    args = parser.parse_args()
    rows = [ln for ln in (ROOT / REGISTER).read_text(encoding="utf-8").splitlines() if LICENSE_LINK in ln]
    if len(rows) != 1:
        print(f"{REGISTER} must list LICENSE exactly once.")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        raw, fix, corrected = (Path(tmp) / name for name in ("raw", "fix", "corrected"))
        _export(args.commit, raw)
        _export(args.commit, fix)
        raw_code, raw_msg = _run(raw / "planning" / "validate_plan.py", raw)
        validator = fix / "planning" / "validate_plan.py"
        source = validator.read_text(encoding="utf-8")
        if _REG_ORIG not in source or _ACT_ORIG not in source:
            print("Baseline validator source differs from the recorded version; refusing to patch.")
            return 2
        validator.write_text(source.replace(_REG_ORIG, _REG_FIX).replace(_ACT_ORIG, _ACT_FIX), encoding="utf-8")
        fix_code, fix_msg = _run(validator, fix)
        _export(args.commit, corrected)
        with (corrected / REGISTER).open("a", encoding="utf-8") as fh:
            fh.write(rows[0] + "\n")
        reg_code, reg_msg = _run(corrected / "planning" / "validate_plan.py", corrected)
    print(f"baseline commit: {args.commit}")
    print(f"unmodified validator (PYTHONUTF8=1): exit={raw_code} :: {raw_msg}")
    print(f"portability-neutralized copy:        exit={fix_code} :: {fix_msg}")
    print(f"unmodified validator, LICENSE row added: exit={reg_code} :: {reg_msg}")
    return 0 if fix_code == 0 and (reg_code == 0 or os.sep != "/") else 1


if __name__ == "__main__":
    raise SystemExit(main())
