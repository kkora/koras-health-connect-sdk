# HC-SDK-059 — Historical backfill

| Field | Value |
|---|---|
| Domain | Synchronization |
| Scope proposal | CONDITIONAL_PROVIDER |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W4 — SDK-G7 |
| Logical component | `synchronization` |
| Requirement | REQ-HC-SDK-059 |
| Test case group | T-HC-SDK-059 |
| Evidence reference | E-HC-SDK-059 — pending |

## Scope and requirement
Execute explicit bounded historical backfill only where user scope, provider history rights/rate limits and requested dates permit.

## Dependencies
[HC-SDK-051](HC-SDK-051.md), [HC-SDK-052](HC-SDK-052.md), [HC-SDK-056](HC-SDK-056.md), [HC-SDK-060](HC-SDK-060.md), [HC-SDK-074](HC-SDK-074.md), [HC-SDK-079](HC-SDK-079.md), [HC-SDK-082](HC-SDK-082.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Backfill tracks windows independently, dedupes replay; provider limits enforced and canceled/denied backfill stops.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Synthetic historical range, partial pages, quota, cursor transitions and revocation.

Test group T-HC-SDK-059: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
Provider-specific implementation and public redistribution require approved legal/terms evidence, actual entitlement, data-type/purpose/AI restrictions, sandbox/device conformance and owner approval. No live access in planning. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-059: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D12, SDK-D13; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R04, R05, R07; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
