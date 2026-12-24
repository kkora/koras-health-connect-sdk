# HC-SDK-081 — Data portability

| Field | Value |
|---|---|
| Domain | Security and privacy |
| Scope proposal | PROPOSED_MVP |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W1 — SDK-G1 / G5 |
| Logical component | `privacy` |
| Requirement | REQ-HC-SDK-081 |
| Test case group | T-HC-SDK-081 |
| Evidence reference | E-HC-SDK-081 — pending |

## Scope and requirement
Define export portability interface for allowed canonical data with provenance and safe formatting; consumer owns export delivery/authorization.

## Dependencies
[HC-SDK-068](HC-SDK-068.md), [HC-SDK-071](HC-SDK-071.md), [HC-SDK-073](HC-SDK-073.md), [HC-SDK-074](HC-SDK-074.md), [HC-SDK-076](HC-SDK-076.md), [HC-SDK-080](HC-SDK-080.md), [HC-SDK-082](HC-SDK-082.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Export includes only source/purpose-permitted data and explicit format; no unrestricted aggregate export, no hidden location/secret leakage.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Synthetic export policy matrix, denial, schema roundtrip, CSV injection and partial failure.

Test group T-HC-SDK-081: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
No live network, unapproved source or real health data in initial implementation/testing. All execution and release authority remains subject to recorded gates. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-081: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D08, SDK-D12, SDK-D13, SDK-D14; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R02, R03, R04, R05; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
