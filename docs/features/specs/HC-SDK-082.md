# HC-SDK-082 — Fail-closed data access policy

| Field | Value |
|---|---|
| Domain | Security and privacy |
| Scope proposal | PROPOSED_MVP |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W1 — SDK-G1 / G5 |
| Logical component | `privacy` |
| Requirement | REQ-HC-SDK-082 |
| Test case group | T-HC-SDK-082 |
| Evidence reference | E-HC-SDK-082 — pending |

## Scope and requirement
Centralize fail-closed decision engine: deny missing context/consent, unknown source/types/purpose or policy errors; issue scoped allow decisions only.

## Dependencies
[HC-SDK-071](HC-SDK-071.md), [HC-SDK-073](HC-SDK-073.md), [HC-SDK-074](HC-SDK-074.md), [HC-SDK-022](HC-SDK-022.md), [HC-SDK-086](HC-SDK-086.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Any unresolved/invalid policy context denies; failures propagate typed error; caller cannot bypass by using adapter directly through public API.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Negative policy matrix, adapter bypass, policy outage, fail-closed exceptions and scope mismatch.

Test group T-HC-SDK-082: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
No live network, unapproved source or real health data in initial implementation/testing. All execution and release authority remains subject to recorded gates. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-082: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D08, SDK-D12, SDK-D13, SDK-D14; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R02, R03, R04, R05; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
