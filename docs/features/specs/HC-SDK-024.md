# HC-SDK-024 — Connection revocation

| Field | Value |
|---|---|
| Domain | Connection management |
| Scope proposal | CONDITIONAL_PROVIDER |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W4 — SDK-G7 |
| Logical component | `connections` |
| Requirement | REQ-HC-SDK-024 |
| Test case group | T-HC-SDK-024 |
| Evidence reference | E-HC-SDK-024 — pending |

## Scope and requirement
Revoke local authorization and remove credential access; optionally call approved provider revocation endpoint only through explicit consented flow.

## Dependencies
[HC-SDK-018](HC-SDK-018.md), [HC-SDK-022](HC-SDK-022.md), [HC-SDK-025](HC-SDK-025.md), [HC-SDK-079](HC-SDK-079.md), [HC-SDK-082](HC-SDK-082.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Local access disabled immediately; failed upstream revoke is tracked without marking it successful; other connections unaffected.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Local revoke, provider endpoint unavailable, racing sync and repeat revoke.

Test group T-HC-SDK-024: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
Provider-specific implementation and public redistribution require approved legal/terms evidence, actual entitlement, data-type/purpose/AI restrictions, sandbox/device conformance and owner approval. No live access in planning. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-024: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D10, SDK-D12, SDK-D13; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R01, R04, R05, R09; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
