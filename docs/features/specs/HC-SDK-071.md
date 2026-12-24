# HC-SDK-071 — User and tenant isolation

| Field | Value |
|---|---|
| Domain | Security and privacy |
| Scope proposal | PROPOSED_MVP |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W1 — SDK-G1 / G5 |
| Logical component | `privacy` |
| Requirement | REQ-HC-SDK-071 |
| Test case group | T-HC-SDK-071 |
| Evidence reference | E-HC-SDK-071 — pending |

## Scope and requirement
Bind all operations to an explicit consumer-owned tenant/subject/connection context; no global mutable user state.

## Dependencies
[HC-SDK-085](HC-SDK-085.md), [HC-SDK-086](HC-SDK-086.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Missing or inconsistent context rejects operations; cross-context records/checkpoints cannot be read or resolved.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Two-tenant/two-user negative tests, absent context, forged record binding.

Test group T-HC-SDK-071: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
No live network, unapproved source or real health data in initial implementation/testing. All execution and release authority remains subject to recorded gates. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-071: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D08, SDK-D12, SDK-D13, SDK-D14; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R02, R03, R04, R05; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
