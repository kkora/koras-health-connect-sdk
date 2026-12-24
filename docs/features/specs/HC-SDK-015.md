# HC-SDK-015 — CSV and JSON import

| Field | Value |
|---|---|
| Domain | Provider connectivity |
| Scope proposal | PROPOSED_MVP |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W2 — SDK-G2 |
| Logical component | `file_import/tabular` |
| Requirement | REQ-HC-SDK-015 |
| Test case group | T-HC-SDK-015 |
| Evidence reference | E-HC-SDK-015 — pending |

## Scope and requirement
Accept documented CSV column mappings and versioned JSON canonical/import formats under bounded streaming validation; reject ambiguous schema and formula injection on export.

## Dependencies
[HC-SDK-061](HC-SDK-061.md), [HC-SDK-062](HC-SDK-062.md), [HC-SDK-063](HC-SDK-063.md), [HC-SDK-064](HC-SDK-064.md), [HC-SDK-065](HC-SDK-065.md), [HC-SDK-066](HC-SDK-066.md), [HC-SDK-067](HC-SDK-067.md), [HC-SDK-068](HC-SDK-068.md), [HC-SDK-069](HC-SDK-069.md), [HC-SDK-071](HC-SDK-071.md), [HC-SDK-073](HC-SDK-073.md), [HC-SDK-076](HC-SDK-076.md), [HC-SDK-082](HC-SDK-082.md), [HC-SDK-083](HC-SDK-083.md), [HC-SDK-092](HC-SDK-092.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Explicit mapping required; row-level errors and limits are deterministic; canonical JSON validates; no spreadsheet formula execution or automatic network access.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Encoding/delimiter/header, null/units, malformed/large JSON, row errors and formula-safe export fixtures.

Test group T-HC-SDK-015: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
No live network, unapproved source or real health data in initial implementation/testing. All execution and release authority remains subject to recorded gates. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-015: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D11, SDK-D18; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R01, R03, R06, R10; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
