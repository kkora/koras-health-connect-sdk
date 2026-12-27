"""Generate implementation registers from executed evidence (ADR-013).

Inputs (nothing is typed by hand):
- ``planning/features.json`` — the preserved baseline catalogue (95 features);
- a JUnit XML file from a full pytest run (feature IDs are recorded as test properties);
- ``git log`` — commits whose subject references a feature ID, and the files they changed;
- the external-status table below, which records *why* a feature is blocked (not whether tests pass).

Outputs:
- planning/implementation/feature-status.json   (five status dimensions per feature)
- planning/implementation/evidence.json         (tests and outcomes, commits, environment)
- planning/implementation/traceability.csv      (requirement → tests → commits → paths)
- docs/implementation/feature-register.md
- docs/implementation/dependency-graph.md
- docs/implementation/test-inventory.md
- an "Implementation record (local)" section appended to each feature specification

Usage: python tooling/build_registers.py --junit build/test-results/junit.xml [--distribution-verified]
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "planning"
OUT = PLAN / "implementation"
DOCS = ROOT / "docs" / "implementation"
MARK_START = "\n## Implementation record (local)\n"

#: External feasibility facts (see docs/implementation/provider-compliance-matrix.md and known-limitations.md).
EXTERNAL: dict[str, tuple[str, str]] = {
    "HC-SDK-001": ("BLOCKED_EXTERNAL_PERMISSION", "Garmin partner access, written authorization and field reference"),
    "HC-SDK-002": ("POLICY_HOLD", "Strava policy hold (SDK-D09); API Policy bars AI use and data combination"),
    "HC-SDK-003": (
        "BLOCKED_EXTERNAL_PERMISSION",
        "Bridge finished and phone-tested by the owner; no approved source policy, distribution entitlement or App Review",
    ),
    "HC-SDK-004": (
        "BLOCKED_EXTERNAL_PERMISSION",
        "Bridge finished and phone-tested by the owner; no approved source policy, no Play health-apps declaration",
    ),
    "HC-SDK-005": ("BLOCKED_EXTERNAL_PERMISSION", "Google Health API restricted-scope verification and CASA"),
    "HC-SDK-006": ("BLOCKED_EXTERNAL_PERMISSION", "Written rights for a public WHOOP adapter; app is Sandbox only"),
    "HC-SDK-007": ("POLICY_HOLD", "Oura policy hold (SDK-D09); agreement restricts AI relay"),
    "HC-SDK-008": ("BLOCKED_EXTERNAL_PERMISSION", "Written rights for source distribution of a Polar adapter"),
    "HC-SDK-009": ("BLOCKED_EXTERNAL_PERMISSION", "COROS partner programme access and non-public terms"),
    "HC-SDK-010": (
        "BLOCKED_ENVIRONMENT",
        "Interface tested with a fake only; Samsung SDK licence, Galaxy device test and partnership",
    ),
    "HC-SDK-011": ("BLOCKED_EXTERNAL_PERMISSION", "Suunto partner application and agreement"),
    "HC-SDK-012": (
        "BLOCKED_EXTERNAL_PERMISSION",
        "FIT redistribution rights unresolved (FIT Protocol License Agreement, SDK-D11); decoder kept local only",
    ),
}
#: Implemented and tested, but distribution needs an external review.
DISTRIBUTION_BLOCKERS: dict[str, str] = {}
HELD = {k for k, v in EXTERNAL.items() if v[0] == "POLICY_HOLD"}
IDS = re.compile(r"HC-SDK-\d{3}")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def commits_by_feature() -> dict[str, list[dict[str, object]]]:
    log = git("log", "--format=%x1e%H%x1f%s", "--name-only")
    out: dict[str, list[dict[str, object]]] = defaultdict(list)
    for chunk in log.split("\x1e")[1:]:
        head, _, files = chunk.partition("\n")
        sha, _, subject = head.partition("\x1f")
        kind = subject.split("(", 1)[0]
        paths = [f for f in files.strip().splitlines() if f]
        for fid in sorted(set(IDS.findall(subject.split(":", 1)[0]))):
            out[fid].append({"sha": sha[:12], "type": kind, "subject": subject[:140], "paths": paths})
    for v in out.values():
        v.reverse()
    return out


def junit_results(path: Path) -> tuple[dict[str, list[dict[str, str]]], dict[str, object]]:
    from defusedxml.ElementTree import parse as safe_parse

    tree = safe_parse(path)
    per: dict[str, list[dict[str, str]]] = defaultdict(list)
    totals: Counter[str] = Counter()
    suite = tree.getroot().find("testsuite") if tree.getroot().tag == "testsuites" else tree.getroot()
    for case in tree.getroot().iter("testcase"):
        outcome = "passed"
        if case.find("failure") is not None or case.find("error") is not None:
            outcome = "failed"
        elif case.find("skipped") is not None:
            outcome = "skipped"
        totals[outcome] += 1
        node = f"{case.get('classname', '')}::{case.get('name', '')}"
        for prop in case.iter("property"):
            if prop.get("name") == "feature":
                per[prop.get("value", "")].append({"test": node, "outcome": outcome})
    meta = {
        "timestamp": suite.get("timestamp") if suite is not None else None,
        "totals": dict(totals),
        "file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name,
    }
    return per, meta


def classify(
    rec: dict[str, object], tests: list[dict[str, str]], commits: list[dict[str, object]], distribution_verified: bool
) -> dict[str, str]:
    fid = str(rec["id"])
    has_feat = any(c["type"] in ("feat", "refactor") for c in commits)
    passed = bool(tests) and all(t["outcome"] == "passed" for t in tests)
    failing = any(t["outcome"] == "failed" for t in tests)
    ext_state, ext_reason = EXTERNAL.get(fid, ("NOT_REQUIRED", ""))
    if fid in HELD:
        impl = "POLICY_HOLD"
    elif ext_state in ("BLOCKED_EXTERNAL_PERMISSION", "BLOCKED_ENVIRONMENT"):
        impl = ext_state
    else:
        impl = "IMPLEMENTED_LOCAL" if has_feat else "NOT_STARTED"
    test_state = "FAILING" if failing else "TESTED_LOCAL" if passed else "NOT_RUN"
    complete = impl == "IMPLEMENTED_LOCAL" and test_state == "TESTED_LOCAL"
    if complete and fid not in DISTRIBUTION_BLOCKERS:
        dist = "READY_LOCAL_CANDIDATE" if distribution_verified else "NOT_READY"
    elif fid in DISTRIBUTION_BLOCKERS:
        dist = "BLOCKED"
    else:
        dist = "NOT_READY"
    final = "COMPLETE_LOCAL" if complete else impl if impl != "IMPLEMENTED_LOCAL" else test_state
    return {
        "technical_implementation": impl,
        "test_execution": test_state,
        "external_permission": ext_state,
        "external_reason": ext_reason or DISTRIBUTION_BLOCKERS.get(fid, ""),
        "formal_acceptance": "NOT_ACCEPTED",
        "distribution_readiness": dist,
        "final_status": final,
    }


def implementation_paths(commits: list[dict[str, object]]) -> list[str]:
    paths: set[str] = set()
    for c in commits:
        for p in c["paths"]:  # type: ignore[union-attr]
            if str(p).startswith(("src/", "mobile/", "samples/", "tooling/", "schemas/")) and (ROOT / str(p)).exists():
                paths.add(str(p))
    return sorted(paths)


def update_spec(
    rec: dict[str, object],
    status: dict[str, str],
    tests: list[dict[str, str]],
    commits: list[dict[str, object]],
    paths: list[str],
) -> None:
    spec = ROOT / str(rec["spec_path"])
    text = spec.read_text(encoding="utf-8")
    text = text.split(MARK_START, 1)[0].rstrip("\n") + "\n"
    shas = ", ".join(f"`{c['sha']}`" for c in commits[:12]) or "none"
    lines = [
        MARK_START.strip("\n"),
        "",
        "Generated by `tooling/build_registers.py` from executed test results and git history. The original sections",
        "above are the unchanged planning baseline. Formal acceptance remains with the owner.",
        "",
        "| Dimension | Status |",
        "|---|---|",
        *(f"| {k.replace('_', ' ').capitalize()} | {v or '—'} |" for k, v in status.items()),
        f"| Mapped tests (executed) | {len(tests)} ({sum(t['outcome'] == 'passed' for t in tests)} passed) |",
        f"| Commits | {shas} |",
        f"| Implementation paths | {', '.join(f'`{p}`' for p in paths[:10]) or '—'} |",
        "",
    ]
    spec.write_text(text + "\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--junit", type=Path, default=ROOT / "build" / "test-results" / "junit.xml")
    ap.add_argument("--distribution-verified", action="store_true")
    ap.add_argument("--no-specs", action="store_true")
    args = ap.parse_args()
    records = json.loads((PLAN / "features.json").read_text(encoding="utf-8"))["records"]
    tests_by, meta = junit_results(args.junit)
    commits_by = commits_by_feature()
    OUT.mkdir(parents=True, exist_ok=True)
    status_rows, evidence, trace_rows = [], [], []
    for rec in records:
        fid = rec["id"]
        tests, commits = tests_by.get(fid, []), commits_by.get(fid, [])
        st = classify(rec, tests, commits, args.distribution_verified)
        paths = implementation_paths(commits)
        status_rows.append({"id": fid, "name": rec["name"], "wave": rec["wave"], "domain": rec["domain"], **st})
        evidence.append(
            {
                "id": fid,
                "evidence_id": rec["evidence_id"],
                "tests": tests,
                "commits": [{k: c[k] for k in ("sha", "type", "subject")} for c in commits],
                "implementation_paths": paths,
                "dependencies": rec["dependencies"],
            }
        )
        trace_rows.append(
            {
                "id": fid,
                "requirement_id": rec["requirement_id"],
                "test_group": rec["test_id"],
                "evidence_id": rec["evidence_id"],
                "tests_executed": len(tests),
                "tests_passed": sum(t["outcome"] == "passed" for t in tests),
                "commits": " ".join(c["sha"] for c in commits),
                "paths": " ".join(paths),
                "final_status": st["final_status"],
            }
        )
        if not args.no_specs:
            update_spec(rec, st, tests, commits, paths)
    env = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_head": git("rev-parse", "--short=12", "HEAD").strip(),
        "junit": meta,
    }
    (OUT / "feature-status.json").write_text(
        json.dumps({"environment": env, "features": status_rows}, indent=1) + "\n", encoding="utf-8"
    )
    (OUT / "evidence.json").write_text(
        json.dumps({"environment": env, "features": evidence}, indent=1) + "\n", encoding="utf-8"
    )
    with (OUT / "traceability.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(trace_rows[0]))
        w.writeheader()
        w.writerows(trace_rows)
    write_markdown(records, status_rows, tests_by, meta, env)
    counts = Counter(r["final_status"] for r in status_rows)
    print(f"{len(status_rows)} features: {dict(sorted(counts.items()))}")
    return 0


def write_markdown(records, status_rows, tests_by, meta, env) -> None:  # type: ignore[no-untyped-def]
    counts = Counter(r["final_status"] for r in status_rows)
    reg = [
        "# SDK-IMP-REG — Feature implementation register (generated)",
        "",
        f"Generated {env['generated_at']} at `{env['git_head']}` from `{meta['file']}` "
        f"(tests: {meta['totals']}). Do not edit by hand; run `tooling/build_registers.py`.",
        "",
        "Summary: "
        + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
        + ". Formal acceptance: none (owner only).",
        "",
        "| ID | Name | Wave | Implementation | Tests | External | Distribution | Final |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in status_rows:
        n = len(tests_by.get(r["id"], []))
        cells = [
            r["id"],
            r["name"],
            r["wave"],
            r["technical_implementation"],
            f"{r['test_execution']} ({n})",
            r["external_permission"],
            r["distribution_readiness"],
            f"**{r['final_status']}**",
        ]
        reg.append("| " + " | ".join(cells) + " |")
    (DOCS / "feature-register.md").write_text("\n".join(reg) + "\n", encoding="utf-8")
    by_id = {r["id"]: r for r in records}
    topo = (PLAN / "topological-order.txt").read_text(encoding="utf-8").split()
    dep = [
        "# SDK-IMP-DAG — Dependency graph (generated)",
        "",
        "Source: `planning/features.json` (unchanged baseline). Order: `planning/topological-order.txt`. "
        "Every edge points to an earlier position; implementation followed this order.",
        "",
        "| # | ID | Wave | Depends on |",
        "|---|---|---|---|",
    ]
    for i, fid in enumerate(topo, 1):
        dep.append(f"| {i} | {fid} | {by_id[fid]['wave']} | {', '.join(by_id[fid]['dependencies']) or '—'} |")
    (DOCS / "dependency-graph.md").write_text("\n".join(dep) + "\n", encoding="utf-8")
    layer = Counter()
    for t in {t["test"] for tests in tests_by.values() for t in tests}:
        parts = t.split("::", 1)[0].split(".")
        layer[parts[1] if len(parts) > 2 and parts[0] == "tests" else "other"] += 1
    inv = [
        "# SDK-IMP-TESTS — Test inventory (generated)",
        "",
        f"From `{meta['file']}`: {meta['totals']}. Feature-tagged tests by layer (a test may map to several features):",
        "",
        "| Layer | Feature-tagged tests |",
        "|---|---|",
        *(f"| {k} | {v} |" for k, v in sorted(layer.items())),
        "",
        "| Feature | Executed | Passed |",
        "|---|---|---|",
    ]
    for r in status_rows:
        ts = tests_by.get(r["id"], [])
        inv.append(f"| {r['id']} | {len(ts)} | {sum(t['outcome'] == 'passed' for t in ts)} |")
    (DOCS / "test-inventory.md").write_text("\n".join(inv) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
