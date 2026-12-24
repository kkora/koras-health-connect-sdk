# SDK-GOV-004 — Change control, evidence and status

## Status model
- Scope disposition: PROPOSED_MVP (W1/2), PROPOSED_LATER (W3), CONDITIONAL_PROVIDER (W4), CONDITIONAL_MOBILE (W5), POLICY_HOLD (002/007). These labels are planning recommendations, not approvals.
- Implementation coverage: NOT_STARTED (no SDK code in planning package). Future coverage must identify actual checked-in implementation paths and test artifacts.
- Formal acceptance: NOT_ACCEPTED until owner receives exact-version evidence and records decision. Proposed features never count as completed. Rejected/deferred remain in catalogue, not renumbered or deleted.
- Gate states: DRAFT, READY_FOR_REVIEW, BLOCKED, APPROVED, APPROVED_WITH_LIMITS, REJECTED. No automatic progression or scope expansion.

## Change workflow
Create a change proposal ID; describe request, motivation, affected features/docs/gates/tests/waves, data categories/provider scopes and license/supply-chain risk. Evaluate dependency and private-product adoption impacts. Record owner decision and independently reviewed revision; update machine-readable catalogue and validate before approval. Publish only approved public-safe changes.

## Evidence
Use reproducible evidence IDs E-HC-SDK-xxx, commit SHA, artifact digest, test IDs, environment/runtime, fixture origin, timestamp and pass/fail/limitations. For provider access, keep approvals, account IDs and contract evidence privately; public documentation contains only permitted capability/status and safe references. For release, retain reproducible artifact digest, SBOM, license notices, provenance, package install smoke, CI result and approval. Missing evidence is a blocker, not a passing result.

## Contributor and branch policy
Owner-directed sole contributor identity `kkora` with no co-author trailers or added collaborator/bot attribution. Authentication and commit author identity must be verified before writes. Proposed one docs-only PR after public-disclosure approval, no main branch mutation without permission. Actual branch protection/check setup requires separate authorization. No implementation in planning PR.
