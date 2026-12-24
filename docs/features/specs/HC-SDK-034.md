# HC-SDK-034 — Heart rate variability (HRV)

| Field | Value |
|---|---|
| Domain | Fitness and health data |
| Scope proposal | PROPOSED_LATER |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W3 — SDK-G3 (expanded scope) |
| Logical component | `metrics/wellness` |
| Requirement | REQ-HC-SDK-034 |
| Test case group | T-HC-SDK-034 |
| Evidence reference | E-HC-SDK-034 — pending |

## Scope and requirement
Represent reported HRV with source metric method (e.g. RMSSD or SDNN), units and measurement window.

## Dependencies
[HC-SDK-062](HC-SDK-062.md), [HC-SDK-066](HC-SDK-066.md), [HC-SDK-067](HC-SDK-067.md), [HC-SDK-068](HC-SDK-068.md), [HC-SDK-069](HC-SDK-069.md), [HC-SDK-070](HC-SDK-070.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Methods are not treated as interchangeable; absent method marked unknown; provider values preserved.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Synthetic HRV methods, unknown method, units and window.

Test group T-HC-SDK-034: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
No live network, unapproved source or real health data in initial implementation/testing. All execution and release authority remains subject to recorded gates. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-034: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D12, SDK-D17; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R02, R08, R11; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
