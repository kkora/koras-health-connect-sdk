# SDK-IMP-001 — Implementation master plan

This document governs implementation of the planning package v0.1 (the authoritative baseline, preserved at commit
`d16e931`). It does not replace the planning documents; it records how they are executed, where they were corrected,
and how evidence is captured. Authority for local execution: [standing-authorization.md](standing-authorization.md).

## Implementation registers

| Register | Location | Maintained by |
|---|---|---|
| Baseline evidence | [baseline-evidence.md](baseline-evidence.md) | manual |
| Plan reconciliation (gaps, contradictions, corrections) | [plan-reconciliation.md](plan-reconciliation.md) | manual |
| Architecture Decision Records | [adr/](adr/) | manual |
| Technical decision register | [technical-decisions.md](technical-decisions.md) | manual |
| Feature implementation register (5 status dimensions) | [`planning/implementation/feature-status.json`](../../planning/implementation/feature-status.json) and [feature-register.md](feature-register.md) | `tooling/build_registers.py` |
| Requirements traceability matrix | [`planning/implementation/traceability.csv`](../../planning/implementation/traceability.csv) | generated |
| Dependency graph | [dependency-graph.md](dependency-graph.md) | generated |
| Execution gate register | [execution-gates.md](execution-gates.md) | manual |
| Risk register (implementation view) | [risk-register.md](risk-register.md) | manual |
| Test inventory | [test-inventory.md](test-inventory.md) | generated |
| Implementation evidence ledger | [`planning/implementation/evidence.json`](../../planning/implementation/evidence.json) | generated from executed test results |
| Known limitations | [known-limitations.md](known-limitations.md) | manual |
| Provider capability and compliance matrix | [provider-compliance-matrix.md](provider-compliance-matrix.md) | manual |
| Provider onboarding (tracker, credentials, activation checklist) | [../guide/provider-onboarding/](../guide/provider-onboarding/README.md) | manual (owner-led) |
| Review findings and dispositions | [review-log.md](review-log.md) | manual |
| Postman / Newman run | [postman-report.md](postman-report.md) | captured run output |
| End-to-end acceptance run | [acceptance-run.md](acceptance-run.md) | captured command output |
| Final implementation report (first branch) | [final-report.md](final-report.md) | manual, from captured evidence |
| Provider integration report: native bridges, blockers and next steps | [provider-integration-report.md](provider-integration-report.md) | manual, from captured evidence |
| Android phone test: record and next steps | [android-device-test.md](android-device-test.md) | manual, from owner-reported results |
| iPhone test: record and next steps | [iphone-device-test.md](iphone-device-test.md) | manual, from owner-reported results |
| Strava and Oura policy review | [strava-oura-policy-decision.md](strava-oura-policy-decision.md) | manual; decision belongs to the owner |

The baseline `planning/features.json`, `planning/traceability.csv` and every specification's original text are kept
unchanged. Implementation status lives in the separate register so the baseline remains verifiable.

## Status vocabulary (five independent dimensions)

| Dimension | Values |
|---|---|
| Technical implementation | NOT_STARTED, IN_PROGRESS, IMPLEMENTED_LOCAL, BLOCKED_EXTERNAL_PERMISSION, BLOCKED_ENVIRONMENT, POLICY_HOLD, DEFERRED |
| Test execution | NOT_RUN, TESTED_LOCAL (all mapped tests executed and passing), FAILING |
| External feasibility / permission | NOT_REQUIRED, UNVERIFIED, BLOCKED_EXTERNAL_PERMISSION, BLOCKED_ENVIRONMENT, POLICY_HOLD |
| Formal acceptance | NOT_ACCEPTED (only the owner can change this) |
| Distribution readiness | NOT_READY, READY_LOCAL_CANDIDATE (built and install-verified locally, not published), BLOCKED |

A feature is **COMPLETE_LOCAL** only when implementation is IMPLEMENTED_LOCAL, tests are TESTED_LOCAL, and no external
permission is outstanding for the implemented scope. COMPLETE_LOCAL never implies provider authorization, legal
compliance, production readiness or formal acceptance.

## Execution approach
1. Waves W1→W5 in `planning/topological-order.txt` order. Each feature: read spec → verify dependencies → implement →
   tests tagged `@pytest.mark.feature("HC-SDK-xxx")` → targeted test run → review → commit `feat(HC-SDK-xxx): …`.
2. Full regression at each wave boundary; independent review after each wave and at the end.
3. Evidence is generated from executed results (`tooling/build_registers.py` reads JUnit output), never typed by hand.
4. Blocked features keep their IDs; shared contracts and denial behaviour are implemented and tested, and the exact
   missing prerequisite is recorded. A commit that documents a blocker is not implementation evidence.

## Architecture summary
Python-first reference SDK (`koras-health-connect-sdk`, import `koras_health_connect`), Pydantic v2 frozen contracts,
JSON Schema snapshots under `schemas/v1/`, fail-closed policy engine, decision-bound adapter reads, ack-then-CAS
checkpoints, offline-by-default. See [adr/](adr/) for the decisions and `docs/guide/` for developer documentation.
