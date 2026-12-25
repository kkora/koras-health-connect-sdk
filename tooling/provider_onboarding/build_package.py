"""Build the provider onboarding Postman package (HC-SDK-090; provider features HC-SDK-001..012).

Usage:
  python tooling/provider_onboarding/build_package.py            # regenerate the public, sanitized files
  python tooling/provider_onboarding/build_package.py --check    # fail if the committed files are stale
  python tooling/provider_onboarding/build_package.py --package  # also build the owner's ZIP under build/

Public outputs (committed): samples/provider_onboarding/postman/ — the KORAS Provider Onboarding and KORAS Google
Health Development collections plus the non-secret environment template.

The ZIP (never committed) adds the documentation and, when present, the owner's private artifacts from
``private/postman/out/`` (the Garmin Personal collection and the private development environment). Every file is
validated and secret-scanned before it is zipped. Nothing here makes a network call.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import spec_environment  # noqa: E402
import spec_google_health  # noqa: E402
import spec_onboarding  # noqa: E402
import validate  # noqa: E402
from postman_lib import EnvVar, collection_json, dumps, environment_json  # noqa: E402

OUT = ROOT / "samples" / "provider_onboarding" / "postman"
DOCS = ROOT / "docs" / "guide" / "provider-onboarding" / "postman"
PRIVATE = ROOT / "private" / "postman" / "out"
BUILD = ROOT / "build" / "provider-onboarding"
PRIVATE_ENV = "koras-private-development.postman_environment.json"
PARENT_DOCS = ("provider-activation-checklist.md", "credential-requirements.md", "provider-onboarding-tracker.md")

PUBLIC: dict[str, str] = {
    "koras-provider-onboarding.postman_collection.json": dumps(collection_json(spec_onboarding.COLLECTION)),
    "koras-google-health-development.postman_collection.json": dumps(collection_json(spec_google_health.COLLECTION)),
    "koras-provider-onboarding.template.postman_environment.json": dumps(
        environment_json(spec_environment.TEMPLATE_NAME, spec_environment.VALUES)
    ),
}


def private_environment(extra: list[EnvVar] | None = None) -> str:
    """The environment the owner selects. Private builders may append their own (non-secret) variables."""
    values = [
        v if v.key != "environment_label" else EnvVar(v.key, "private-development", v.description)
        for v in spec_environment.VALUES
    ]
    return dumps(environment_json(spec_environment.PRIVATE_NAME, values + (extra or [])))


def write_public(check: bool) -> list[str]:
    stale = []
    OUT.mkdir(parents=True, exist_ok=True)
    for name, text in PUBLIC.items():
        path = OUT / name
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(name)
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
    return stale


def remove_tree(path: Path, attempts: int = 10) -> None:
    """rmtree with retries: on Windows an indexer or editor may briefly hold a just-written file."""
    for i in range(attempts):
        try:
            shutil.rmtree(path)
            return
        except OSError:
            if i == attempts - 1:
                raise
            time.sleep(0.5)


def package() -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%d")
    stage = BUILD / f"koras-provider-postman-onboarding-{stamp}"
    if stage.exists():
        remove_tree(stage)
    (stage / "collections").mkdir(parents=True)
    (stage / "environments").mkdir()
    (stage / "docs").mkdir()
    for name in PUBLIC:
        sub = "environments" if "environment" in name else "collections"
        shutil.copy2(OUT / name, stage / sub / name)
    private_files = sorted(PRIVATE.glob("*.json")) if PRIVATE.is_dir() else []
    if not any(p.name == PRIVATE_ENV for p in private_files):  # no private builder output: public variables only
        (stage / "environments" / PRIVATE_ENV).write_text(private_environment(), encoding="utf-8", newline="\n")
    for p in private_files:
        sub = "environments" if "environment" in p.name else "collections"
        shutil.copy2(p, stage / sub / p.name)
    # Documentation: README at the root, everything else under docs/, with links rewritten for that layout.
    docs = [*sorted(DOCS.glob("*.md")), *(DOCS.parent / n for n in PARENT_DOCS)]
    if (PRIVATE.parent / "docs").is_dir():
        docs += sorted((PRIVATE.parent / "docs").glob("*.md"))
    for p in docs:
        text = p.read_text(encoding="utf-8").replace("](../", "](")
        if p.name == "IMPORT-GUIDE.md":
            text = re.sub(r"\]\(([A-Za-z0-9-]+\.md)", r"](docs/\1", text)
            (stage / "README.md").write_text(text, encoding="utf-8", newline="\n")
        else:
            (stage / "docs" / p.name).write_text(text, encoding="utf-8", newline="\n")

    errors = validate.check_files(
        sorted((stage / "collections").glob("*.json")), sorted((stage / "environments").glob("*.json"))
    )
    if errors:
        raise SystemExit("package validation failed:\n  " + "\n  ".join(errors))
    scan = subprocess.run([sys.executable, str(ROOT / "tooling" / "scan_secrets.py"), str(stage)], check=False)
    if scan.returncode != 0:
        raise SystemExit("secret scan failed on the staged package")

    files = sorted(p for p in stage.rglob("*") if p.is_file())
    manifest = {
        "package": stage.name,
        "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "validation": {"json": "all files parse", "references": "all {{variables}} resolve", "secret_scan": "0"},
        "private_artifacts_included": [p.name for p in private_files],
        "files": [
            {"path": p.relative_to(stage).as_posix(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for p in files
        ],
    }
    (stage / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    zip_path = BUILD / f"{stage.name}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(stage.rglob("*")):
            if p.is_file():
                z.write(p, f"{stage.name}/{p.relative_to(stage).as_posix()}")
    remove_tree(stage)  # keep only the ZIP: no loose private copies in the working tree
    return zip_path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if committed public files are stale")
    ap.add_argument("--package", action="store_true", help="build the owner ZIP under build/provider-onboarding/")
    args = ap.parse_args()
    stale = write_public(args.check)
    if stale:
        print("stale provider onboarding files (run build_package.py):", ", ".join(stale))
        return 1
    errors = validate.check_files(
        [OUT / n for n in PUBLIC if "collection" in n], [OUT / n for n in PUBLIC if "environment" in n]
    )
    if errors:
        print("validation failed:\n  " + "\n  ".join(errors))
        return 1
    if args.package:
        print("package:", package())
    print("provider onboarding files are current and valid" if args.check else "provider onboarding files written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
