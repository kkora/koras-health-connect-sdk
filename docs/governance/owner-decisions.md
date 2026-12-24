# SDK-GOV-002 — Owner decision and approval ledger

All items below are proposals unless explicitly recorded as observed or owner-selected. No silent approval, no provider activation.

| Decision | Question / proposed decision | Status | Required evidence / consequence |
|---|---|---|---|
| SDK-D01 | Repository owner/name/visibility: kkora/koras-health-connect-sdk, public | VERIFIED OBSERVATION | Repo ID 1509738758, default main, personal owner. Preserve existing repo. |
| SDK-D02 | Apache-2.0 for owned SDK code | VERIFIED OBSERVATION | Existing LICENSE begins Apache License Version 2.0; check full text and third-party notices before release. |
| SDK-D03 | Contributor identity kkora only; no Claude/Copilot co-author trailers or added collaborators | OWNER DIRECTIVE | Verify author/committer identity and permissions before any git write; no bot author substitution. |
| SDK-D04 | SDK boundary/provider adapters/schema/sync/privacy, no hosted product, analytics or MCP service | PROPOSED | Agree public/private architecture and portable consumer interfaces. |
| SDK-D05 | Python-first reference implementation and JSON schema; optional native bridges later | OPEN | Compare Python, TypeScript, .NET against consuming stacks, developer demand, tooling, packaging, compatibility. |
| SDK-D06 | One core distribution first with optional extras; split packages only justified by complexity | OPEN | Approve proposed package namespace, registry ownership and supported runtime matrix after checking availability. |
| SDK-D07 | W1+W2 (52) proposed MVP; W3/W4/W5 gated later | OPEN | Approve per-feature scope and release order; no assumption all 95 ship together. |
| SDK-D08 | Offline and synthetic default, all live provider access disabled | PROPOSED | Approve data policy, source rights, denied defaults, negative tests. |
| SDK-D09 | Maintain Strava/Oura policy holds; no adapter work until legal and owner reconsideration | OPEN — HOLD | Reconcile previous product exclusions; primary terms/legal opinion and permission covering intended use. |
| SDK-D10 | Provider per-source approval and distribution rights matrix | OPEN | Current official agreement, account entitlement, scope, allowed use/disclosure/retention, sandbox and distribution approval. |
| SDK-D11 | File parser format/license and dependency choices | OPEN | Review FIT SDK/file format rights and parser dependency licenses; GPX/TCX/CSV/JSON scope and synthetic fixtures. |
| SDK-D12 | Context, consent grant, source policy and consumer proof interfaces | OPEN | Approve schema field/classification matrix, policy evaluation and audit/revocation guarantees. |
| SDK-D13 | Storage encryption, checkpoint atomicity and retention responsibility boundary | OPEN | Validate consumer adapter contract, threat model, evidence semantics; avoid false guarantees. |
| SDK-D14 | MCP not bundled; product-specific MCP remains in private consumer | OPEN | Approve explicit AI-disclosure policy and adoption/security test boundary. |
| SDK-D15 | Branching, docs-only PR and release governance | OPEN | Approval to publish docs to public repo; choose branch rules, required checks and release workflow; no GitHub settings changes in planning. |
| SDK-D16 | Release artifact signing/provenance, registry trusted publishing and version plan | OPEN | Verified registry identity, approval workflow, supply-chain tests, license compatibility and rollback. |
| SDK-D17 | Metrics supported only when source-provided and permitted; no clinical claims or predictions | PROPOSED | Approve metric dictionary, validation and non-clinical scope. |
| SDK-D18 | Public docs/samples contain synthetic data only; confidential decision/provider evidence retained privately | PROPOSED | Independent disclosure review and evidence location policy; approve public subset. |
| SDK-D19 | Native mobile bridge repos/packages and distribution timing | OPEN | App permissions/entitlements, native packaging and vendor redistribution rights; separate native pilot. |
| SDK-D20 | Health Connect private adoption/gate dependency | OPEN | Reconcile current private requirements, pin release, contract/security conformance, owner acceptance separate from SDK release. |

## Approval record template
Decision/gate ID; reviewed version and commit/file checksum; disposition APPROVED / APPROVED WITH QUALIFICATION / DEFERRED / REJECTED; exact scope; evidence links (private where sensitive); limitations and residual risks; owner identity; UTC timestamp; re-review trigger. Until signed off, no gate progresses and no publication/implementation authorization is implied.
