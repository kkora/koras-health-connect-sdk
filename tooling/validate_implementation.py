"""Implementation conformance validator (separate from the preserved planning validator).

Usage: python tooling/validate_implementation.py   (exit 1 if any check fails)

Checks that the implementation is consistent with the preserved planning baseline and with the repository's
status-honesty and safety rules:

 1. the planning baseline files are byte-identical to the baseline commit (skipped outside a git checkout);
 2. the implementation register covers exactly the 95 baseline features with the documented status vocabulary;
 3. status rules: formal acceptance is never claimed, COMPLETE_LOCAL needs IMPLEMENTED_LOCAL + TESTED_LOCAL,
    READY_LOCAL_CANDIDATE needs COMPLETE_LOCAL, provider features 001-011 are never implemented or complete;
 4. Strava (HC-SDK-002) and Oura (HC-SDK-007) stay on policy hold in the register, the source policies, the
    catalog and the held-family check;
 5. every feature has at least one test carrying its feature marker;
 6. the core package imports no web framework, database, MCP library, AI SDK or HTTP client;
 7. generated artifacts (JSON Schemas, public API snapshot, reference API/Postman files) are current;
 8. the document register lists every document exactly once and nothing that is missing.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

BASELINE_COMMIT = "d16e931"
BASELINE_FILES = (
    "planning/validate_plan.py",
    "planning/features.json",
    "planning/topological-order.txt",
    "planning/traceability.csv",
    "planning/original-feature-ids.json",
)
VOCAB = {
    "technical_implementation": {
        "NOT_STARTED",
        "IN_PROGRESS",
        "IMPLEMENTED_LOCAL",
        "BLOCKED_EXTERNAL_PERMISSION",
        "BLOCKED_ENVIRONMENT",
        "POLICY_HOLD",
        "DEFERRED",
    },
    "test_execution": {"NOT_RUN", "TESTED_LOCAL", "FAILING"},
    "external_permission": {
        "NOT_REQUIRED",
        "UNVERIFIED",
        "BLOCKED_EXTERNAL_PERMISSION",
        "BLOCKED_ENVIRONMENT",
        "POLICY_HOLD",
    },
    "formal_acceptance": {"NOT_ACCEPTED"},
    "distribution_readiness": {"NOT_READY", "READY_LOCAL_CANDIDATE", "BLOCKED"},
}
PROVIDERS = {f"HC-SDK-{n:03d}" for n in range(1, 12)}
HELD = {"HC-SDK-002": "strava", "HC-SDK-007": "oura"}
FORBIDDEN_IMPORTS = re.compile(
    r"^\s*(?:from|import)\s+(fastapi|flask|django|starlette|uvicorn|sqlalchemy|psycopg|pymongo|redis|mcp|anthropic|"
    r"openai|langchain|requests|httpx2?|aiohttp|boto3|urllib\.request|urllib3|http\.client)\b",
    re.MULTILINE,
)


class Report:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.notes: list[str] = []

    def check(self, ok: bool, label: str) -> None:
        print(("PASS " if ok else "FAIL ") + label)
        if not ok:
            self.failures.append(label)


def baseline_preserved(r: Report) -> None:
    for rel in BASELINE_FILES:
        try:
            original = subprocess.run(
                ["git", "show", f"{BASELINE_COMMIT}:{rel}"], cwd=ROOT, capture_output=True, check=True
            ).stdout
        except (OSError, subprocess.CalledProcessError):
            if "--allow-missing-baseline" in sys.argv:  # e.g. an unpacked sdist
                r.notes.append("baseline comparison skipped (--allow-missing-baseline; no git history)")
                print("SKIP baseline comparison (no git history)")
                return
            r.check(False, f"baseline commit {BASELINE_COMMIT} unavailable (use a full clone)")
            return
        current = (ROOT / rel).read_bytes()
        r.check(current.replace(b"\r\n", b"\n") == original.replace(b"\r\n", b"\n"), f"baseline unchanged: {rel}")


def register(r: Report) -> list[dict[str, str]]:
    baseline = {f["id"] for f in json.loads((ROOT / "planning/features.json").read_text(encoding="utf-8"))["records"]}
    rows = json.loads((ROOT / "planning/implementation/feature-status.json").read_text(encoding="utf-8"))["features"]
    ids = [row["id"] for row in rows]
    r.check(len(baseline) == 95 and set(ids) == baseline and len(ids) == len(set(ids)), "register covers 95 features")
    bad = [(row["id"], k, row[k]) for row in rows for k, allowed in VOCAB.items() if row[k] not in allowed]
    r.check(not bad, f"status vocabulary respected{'' if not bad else f' {bad[:3]}'}")
    for row in rows:
        fid, final = row["id"], row["final_status"]
        backed = row["technical_implementation"] == "IMPLEMENTED_LOCAL" and row["test_execution"] == "TESTED_LOCAL"
        if final == "COMPLETE_LOCAL" and not backed:
            r.check(False, f"{fid} COMPLETE_LOCAL without implementation and passing tests")
        if row["distribution_readiness"] == "READY_LOCAL_CANDIDATE" and final != "COMPLETE_LOCAL":
            r.check(False, f"{fid} READY_LOCAL_CANDIDATE without COMPLETE_LOCAL")
        if fid in PROVIDERS and (row["technical_implementation"] == "IMPLEMENTED_LOCAL" or final == "COMPLETE_LOCAL"):
            r.check(False, f"{fid} provider feature claimed implemented without recorded approval")
    r.check(all(row["formal_acceptance"] == "NOT_ACCEPTED" for row in rows), "formal acceptance never claimed")
    r.check(
        all(row["final_status"] != "COMPLETE_LOCAL" for row in rows if row["id"] in PROVIDERS),
        "provider features 001-011 not complete",
    )
    return rows


def holds(r: Report, rows: list[dict[str, str]]) -> None:
    from koras_health_connect.privacy.source_policy import SourceStatus, builtin_policies, is_held
    from koras_health_connect.providers.catalog import BY_FEATURE, CatalogStatus

    by_id = {row["id"]: row for row in rows}
    policies = {p.source_id: p for p in builtin_policies()}
    for fid, source in HELD.items():
        r.check(by_id[fid]["final_status"] == "POLICY_HOLD", f"{fid} register: POLICY_HOLD")
        r.check(policies[source].status is SourceStatus.POLICY_HOLD, f"{fid} source policy: POLICY_HOLD")
        r.check(BY_FEATURE[fid].status is CatalogStatus.POLICY_HOLD, f"{fid} catalog: POLICY_HOLD")
        r.check(is_held(source) and is_held(source + "_v2"), f"{fid} held family enforced")


def tests_tagged(r: Report, rows: list[dict[str, str]]) -> None:
    """From executed evidence (JUnit feature properties collected by build_registers), and every test listed in
    the ledger must still exist, so a stale ledger cannot vouch for deleted tests."""
    evidence = json.loads((ROOT / "planning/implementation/evidence.json").read_text(encoding="utf-8"))
    entries = evidence["features"] if isinstance(evidence, dict) else evidence
    stale: list[str] = []
    passed: set[str] = set()
    for e in entries:
        live = []
        for t in e["tests"]:
            module, _, name = t["test"].partition("::")
            path = ROOT / (module.replace(".", "/") + ".py")
            func = name.split("[", 1)[0]
            if not path.exists() or not re.search(rf"def {re.escape(func)}\(", path.read_text(encoding="utf-8")):
                stale.append(t["test"])
            else:
                live.append(t)
        if live and all(t["outcome"] == "passed" for t in live) and len(live) == len(e["tests"]):
            passed.add(e["id"])
    r.check(not stale, f"evidence ledger lists only existing tests{'' if not stale else f' (stale: {stale[:3]})'}")
    missing = sorted({row["id"] for row in rows} - passed)
    r.check(
        not missing,
        f"every feature has executed, passing tagged tests{'' if not missing else f' (missing {missing[:5]})'}",
    )


def core_boundaries(r: Report) -> None:
    offenders = [
        p.relative_to(ROOT).as_posix()
        for p in (ROOT / "src" / "koras_health_connect").rglob("*.py")
        if FORBIDDEN_IMPORTS.search(p.read_text(encoding="utf-8"))
    ]
    r.check(
        not offenders, f"core imports no frameworks/MCP/AI SDKs/HTTP clients{'' if not offenders else f' {offenders}'}"
    )


def documents_registered(r: Report, root: Path = ROOT) -> None:
    register_file = root / "docs" / "governance" / "document-register.md"
    links = re.findall(r"\]\(([^)]+)\)", register_file.read_text(encoding="utf-8"))
    listed = [(register_file.parent / link).resolve() for link in links]
    found = [*(root / "docs").rglob("*"), *root.glob("*.md"), *(root / "samples").rglob("*.md")]
    found += [root / name for name in ("LICENSE", "NOTICE", "mobile/README.md")]
    documents = {p.resolve() for p in found if p.is_file() and not p.name.startswith(".")}

    def names(paths: set[Path]) -> list[str]:
        return sorted(p.relative_to(root.resolve()).as_posix() for p in paths)[:3]

    unlisted, missing = documents - set(listed), {p for p in listed if not p.is_file()}
    r.check(not unlisted, f"every document is registered{f' (unlisted: {names(unlisted)})' if unlisted else ''}")
    r.check(not missing, f"registered documents exist{f' (missing: {names(missing)})' if missing else ''}")
    r.check(len(listed) == len(set(listed)), "no document is registered twice")


def generated_current(r: Report) -> None:
    for script, args in (
        ("tooling/export_schemas.py", ["--check"]),
        ("tooling/api_snapshot.py", ["--check"]),
        ("tooling/postman/build_collection.py", ["--check"]),
    ):
        try:
            done = subprocess.run(
                [sys.executable, str(ROOT / script), *args], check=False, cwd=ROOT, capture_output=True, text=True
            )
        except OSError as exc:
            r.check(False, f"{script} could not run: {exc}")
            continue
        if script.endswith("build_collection.py") and "No module named 'fastapi'" in (done.stderr or ""):
            r.notes.append("reference API artifacts not checked (fastapi not installed)")
            print("SKIP reference API artifacts (fastapi not installed)")
            continue
        r.check(done.returncode == 0, f"generated artifacts current: {script}")


def main() -> int:
    r = Report()
    baseline_preserved(r)
    rows = register(r)
    holds(r, rows)
    tests_tagged(r, rows)
    core_boundaries(r)
    documents_registered(r)
    generated_current(r)
    for note in r.notes:
        print("NOTE", note)
    print(f"\nconformance: {'FAILED' if r.failures else 'PASSED'} ({len(r.failures)} failure(s))")
    return 1 if r.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
