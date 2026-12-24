# HC-SDK-090 — Sample applications

| Field | Value |
|---|---|
| Domain | Developer experience |
| Scope proposal | PROPOSED_MVP |
| Implementation coverage | NOT_STARTED |
| Formal acceptance | NOT_ACCEPTED |
| Target wave and gate | W2 — SDK-G6 |
| Logical component | `samples` |
| Requirement | REQ-HC-SDK-090 |
| Test case group | T-HC-SDK-090 |
| Evidence reference | E-HC-SDK-090 — pending |

## Scope and requirement
Provide runnable offline/sample programs for synthetic provider and approved file import with redacted output; no credentials or real data.

## Dependencies
[HC-SDK-055](HC-SDK-055.md), [HC-SDK-088](HC-SDK-088.md), [HC-SDK-089](HC-SDK-089.md), [HC-SDK-082](HC-SDK-082.md)

Dependencies must be accepted for the relevant scope; qualifying rollout/provider approvals are additional prerequisites, not just graph edges. See [implementation roadmap](../../execution/implementation-roadmap.md).

## Acceptance criteria
Samples run in isolated environment without contacting external providers; failure/consent example present; dependency versions declared.

Owner and independent reviewer must verify the stated criteria against exact implementation version and test output. Implementation coverage does not imply formal acceptance.

## Test design
Clean environment smoke, network denial, fixture scan and output redaction.

Test group T-HC-SDK-090: define executable positive, negative and boundary fixtures for the stated behaviors; use synthetic data only by default, and permissioned sandbox/device tests only after specific approval. Record pass/fail, exact version, environment, fixture origin, evidence and limitations.

## Security and scope guardrail
No live network, unapproved source or real health data in initial implementation/testing. All execution and release authority remains subject to recorded gates. Enforce applicable scoped identity, consent/source authorization, data minimization, safe errors and privacy-preserving logs. Consumer-managed persistence/end-to-end obligations are separate; do not claim diagnosis, implied provider permission or private product acceptance.

## Evidence and approval
- Evidence E-HC-SDK-090: code/version references, test results, independent assessment, applicable license/permission record, limitations and owner decision. No evidence captured yet.
- Owner decisions: SDK-D04, SDK-D05, SDK-D06, SDK-D07, SDK-D16, SDK-D18; see [owner decision ledger](../../governance/owner-decisions.md).
- Risks: R03, R10, R12, R16; see [risk register](../../governance/risk-register.md).
- Approval: NOT_ACCEPTED; no gate advanced.
