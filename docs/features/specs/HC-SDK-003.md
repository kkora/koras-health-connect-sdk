# HC-SDK-003 — Apple HealthKit integration

| Field | Value |
|---|---|
| Domain | Provider connectivity |
| Scope proposal | CONDITIONAL_MOBILE |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W5 — SDK-G8 |
| Logical component | `mobile/ios` |
| Requirement | REQ-HC-SDK-003 |
| Test case group | T-HC-SDK-003 |
| Evidence reference | E-HC-SDK-003 — pending |

## Scope and requirement
Native Swift HealthKit bridge reads only explicitly authorized data types on supported devices and emits canonical envelopes through a consented handoff; no server-side HealthKit connection.

## Dependencies
[HC-SDK-083](HC-SDK-083.md), [HC-SDK-085](HC-SDK-085.md), [HC-SDK-087](HC-SDK-087.md), [HC-SDK-092](HC-SDK-092.md), [HC-SDK-022](HC-SDK-022.md), [HC-SDK-023](HC-SDK-023.md), [HC-SDK-025](HC-SDK-025.md), [HC-SDK-060](HC-SDK-060.md), [HC-SDK-068](HC-SDK-068.md), [HC-SDK-074](HC-SDK-074.md), [HC-SDK-079](HC-SDK-079.md), [HC-SDK-082](HC-SDK-082.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Unsupported devices, missing authorization and revoked permission result in no export; paged samples preserve source/time; consented handoff is scoped and documented.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Native permission/device tests, synthetic handoff contract and denied/export scenarios; real device use only after approval.

Test group T-HC-SDK-003: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
Provider-specific implementation and public redistribution require approved legal/terms evidence, actual entitlement, data-type/purpose/AI restrictions, sandbox/device conformance and owner approval. No live access in planning. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-003: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D08, SDK-D10, SDK-D18, SDK-D19; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R01, R02, R09, R10, R17; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
