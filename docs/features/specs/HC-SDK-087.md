# HC-SDK-087 — Provider capability registry

| Field | Value |
|---|---|
| Domain | Developer experience |
| Scope proposal | PROPOSED_MVP |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W1 — SDK-G1 |
| Logical component | `core` |
| Requirement | REQ-HC-SDK-087 |
| Test case group | T-HC-SDK-087 |
| Evidence reference | E-HC-SDK-087 — pending |

## Scope and requirement
Register source IDs, declared capabilities, contract version and policy readiness with controlled lookup; distinguish candidate vs enabled.

## Dependencies
[HC-SDK-083](HC-SDK-083.md), [HC-SDK-084](HC-SDK-084.md), [HC-SDK-082](HC-SDK-082.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Unknown/duplicate/disabled source fails closed; registry contains no implicit permissions or live network discovery.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Synthetic registration collisions, disabled source and incompatible version.

Test group T-HC-SDK-087: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
No live network, unapproved source or real health data in initial implementation/testing. All execution and release authority remains subject to recorded gates. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-087: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D12, SDK-D18; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R03, R10, R12, R16; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
