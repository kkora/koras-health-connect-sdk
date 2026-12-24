# HC-SDK-078 — User data deletion

| Field | Value |
|---|---|
| Domain | Security and privacy |
| Scope proposal | PROPOSED_MVP |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W1 — SDK-G1 / G5 |
| Logical component | `privacy` |
| Requirement | REQ-HC-SDK-078 |
| Test case group | T-HC-SDK-078 |
| Evidence reference | E-HC-SDK-078 — pending |

## Scope and requirement
Define scoped idempotent deletion orchestration contract and evidence receipt from consumer storage; no claim of deletion without acknowledgment.

## Dependencies
[HC-SDK-071](HC-SDK-071.md), [HC-SDK-074](HC-SDK-074.md), [HC-SDK-077](HC-SDK-077.md), [HC-SDK-079](HC-SDK-079.md), [HC-SDK-080](HC-SDK-080.md), [HC-SDK-082](HC-SDK-082.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Request scoped to authorized subject; repeat safe; partial failure remains incomplete; no upstream deletion without explicit permission.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Synthetic storage partial/full delete, wrong scope, repeated request and evidence completeness.

Test group T-HC-SDK-078: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
No live network, unapproved source or real health data in initial implementation/testing. All execution and release authority remains subject to recorded gates. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-078: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D08, SDK-D12, SDK-D13, SDK-D14; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R02, R03, R04, R05; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
