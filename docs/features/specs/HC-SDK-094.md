# HC-SDK-094 — Extensible provider registration

| Field | Value |
|---|---|
| Domain | Developer experience |
| Scope proposal | PROPOSED_MVP |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W1 — SDK-G1 |
| Logical component | `core` |
| Requirement | REQ-HC-SDK-094 |
| Test case group | T-HC-SDK-094 |
| Evidence reference | E-HC-SDK-094 — pending |

## Scope and requirement
Provide controlled explicit extension registration via dependency injection; no automatic untrusted plugin loading.

## Dependencies
[HC-SDK-083](HC-SDK-083.md), [HC-SDK-084](HC-SDK-084.md), [HC-SDK-087](HC-SDK-087.md), [HC-SDK-092](HC-SDK-092.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Extension must declare contract version and policy metadata; invalid/conflicting adapter rejected; no arbitrary network access on registration.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
External synthetic adapter, version mismatch, duplicate ID, disabled/malicious registration.

Test group T-HC-SDK-094: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
No live network, unapproved source or real health data in initial implementation/testing. All execution and release authority remains subject to recorded gates. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-094: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D12, SDK-D18; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R03, R10, R12, R16; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
