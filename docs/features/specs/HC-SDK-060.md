# HC-SDK-060 — Synchronization checkpoint and status

| Field | Value |
|---|---|
| Domain | Synchronization |
| Scope proposal | PROPOSED_MVP |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W2 — SDK-G4 |
| Logical component | `synchronization` |
| Requirement | REQ-HC-SDK-060 |
| Test case group | T-HC-SDK-060 |
| Evidence reference | E-HC-SDK-060 — pending |

## Scope and requirement
Define opaque checkpoint/status contract by tenant, subject, provider/connection, query fingerprint and schema version; consumer persists atomically.

## Dependencies
[HC-SDK-068](HC-SDK-068.md), [HC-SDK-071](HC-SDK-071.md), [HC-SDK-082](HC-SDK-082.md), [HC-SDK-085](HC-SDK-085.md), [HC-SDK-086](HC-SDK-086.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Checkpoint advances after explicit durable acknowledgement and never on partial failure; mismatched context/version rejected; no token or health values leaked.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Replay, failure before/after ack, concurrent updates, invalid scope and rollback tests.

Test group T-HC-SDK-060: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
No live network, unapproved source or real health data in initial implementation/testing. All execution and release authority remains subject to recorded gates. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-060: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D12, SDK-D13; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R04, R05, R07; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
