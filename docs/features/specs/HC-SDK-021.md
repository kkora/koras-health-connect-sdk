# HC-SDK-021 — Reconnection management

| Field | Value |
|---|---|
| Domain | Connection management |
| Scope proposal | CONDITIONAL_PROVIDER |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W4 — SDK-G7 |
| Logical component | `connections` |
| Requirement | REQ-HC-SDK-021 |
| Test case group | T-HC-SDK-021 |
| Evidence reference | E-HC-SDK-021 — pending |

## Scope and requirement
Reconnect a specific provider connection with renewed consent while preserving identity and preventing stale grants from reactivation.

## Dependencies
[HC-SDK-016](HC-SDK-016.md), [HC-SDK-018](HC-SDK-018.md), [HC-SDK-020](HC-SDK-020.md), [HC-SDK-022](HC-SDK-022.md), [HC-SDK-024](HC-SDK-024.md), [HC-SDK-025](HC-SDK-025.md), [HC-SDK-079](HC-SDK-079.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
New consent version and token replace old state atomically; failed reconnect remains denied; old connection cannot accidentally change another user's scope.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Revoked/stale grants, mismatched account, cancellation and reconnect failure tests.

Test group T-HC-SDK-021: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
Provider-specific implementation and public redistribution require approved legal/terms evidence, actual entitlement, data-type/purpose/AI restrictions, sandbox/device conformance and owner approval. No live access in planning. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-021: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D10, SDK-D12, SDK-D13; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R01, R04, R05, R09; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
