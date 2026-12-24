# HC-SDK-055 — Manual synchronization

| Field | Value |
|---|---|
| Domain | Synchronization |
| Scope proposal | PROPOSED_MVP |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W2 — SDK-G4 |
| Logical component | `synchronization` |
| Requirement | REQ-HC-SDK-055 |
| Test case group | T-HC-SDK-055 |
| Evidence reference | E-HC-SDK-055 — pending |

## Scope and requirement
Expose explicit manual import/sync invocation with scoped context, bounded work, cancellation and result status.

## Dependencies
[HC-SDK-083](HC-SDK-083.md), [HC-SDK-084](HC-SDK-084.md), [HC-SDK-086](HC-SDK-086.md), [HC-SDK-088](HC-SDK-088.md), [HC-SDK-060](HC-SDK-060.md), [HC-SDK-082](HC-SDK-082.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
No automatic network by default; consumer controls invocation; invalid context denied; status does not expose raw data.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Fake provider/file manual run, user cancellation, invalid config and redacted result.

Test group T-HC-SDK-055: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
No live network, unapproved source or real health data in initial implementation/testing. All execution and release authority remains subject to recorded gates. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-055: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D07, SDK-D12, SDK-D13; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R04, R05, R07; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
