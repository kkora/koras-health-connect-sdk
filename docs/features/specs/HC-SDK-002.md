# HC-SDK-002 — Strava integration

| Field | Value |
|---|---|
| Domain | Provider connectivity |
| Scope proposal | POLICY_HOLD |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W4 — SDK-G7 |
| Logical component | `providers/strava` |
| Requirement | REQ-HC-SDK-002 |
| Test case group | T-HC-SDK-002 |
| Evidence reference | E-HC-SDK-002 — pending |

## Scope and requirement
Retain the proposed Strava capability solely for traceability while its previous exclusion is reconciled; no connector or alternative ingestion path that defeats the restriction.

## Dependencies
[HC-SDK-083](HC-SDK-083.md), [HC-SDK-087](HC-SDK-087.md), [HC-SDK-092](HC-SDK-092.md), [HC-SDK-016](HC-SDK-016.md), [HC-SDK-022](HC-SDK-022.md), [HC-SDK-023](HC-SDK-023.md), [HC-SDK-074](HC-SDK-074.md), [HC-SDK-075](HC-SDK-075.md), [HC-SDK-082](HC-SDK-082.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Policy-hold remains until documented legal and owner reconsideration; disabled approach rejects all Strava API requests and AI disclosure; permitted alternatives are separately approved.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Negative provider registration, network-block and AI disclosure tests; no live call or copied source data.

Test group T-HC-SDK-002: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
POLICY HOLD: no adapter implementation, activation or data relay; only reconsider after qualified legal review and explicit owner approval. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-002: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D08, SDK-D09, SDK-D10, SDK-D18; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R01, R02, R09, R10; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
