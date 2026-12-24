# SDK-EXE-002 — Planning and execution gates

Planning P0–P10 develops/approves the proposal. Execution SDK-G0–G10 begins only after P10 and owner authorization. Gates below are draft; none accepted by this package.

## Planning phases
| Phase | Scope and prerequisites | Acceptance criteria / evidence | Key risk or decision |
|---|---|---|---|
| P0 | Preliminary discovery; source register, repository verified | SDK-DIS-001/002, evidence dates; open rights flagged | No provider access; D08–D11 |
| P1 | Charter, baseline and governance; P0 | GOV docs, unique 95 IDs and proposed scope | Scope drift; D04/D07 |
| P2 | Feature specifications; P1 | 95 individual specs with criteria, tests, deps and traceability | Missing/unsupported metrics |
| P3 | Architecture/stack selection; P2 | ARC-001/002/004 and decisions reviewed | Language/runtime uncertain; D05/D06/D12 |
| P4 | Repository/package folder design; P3 | ARC-003, public/private boundary, contributor policy | No unauthorized writes; D03/D15 |
| P5 | Security/privacy and provider review; P3 | SEC docs, policy matrix, reviewed applicable obligations | Permission and disclosure blockers; D08–D13/D17 |
| P6 | Implementation roadmap; P2–P5 | Waves, DAG, gates, dependency and scope mapping | Batch scope drift; D07 |
| P7 | Test architecture/CI evidence; P6 | TST docs, traceability and negative test coverage | False completion; D13/D16 |
| P8 | Licensing, public distribution and release; P3–P7 | Release plan, dependency/license review approach | Supply chain and public rights; D02/D16 |
| P9 | Private adoption and MCP boundary; P8 | Adoption contract, mapping plan and AI denial | Private leakage; D14/D20 |
| P10 | Independent planning review and owner approval; P0–P9 | Validated draft, review findings and corrections, versioned acceptance with explicit approved scope/publication | D01–D20 relevant dispositions recorded |

No P phase formally closes on draft completion. Owner approval and actual required evidence are separate.

## Execution gate register
| Gate | Scope | Dependency | Required acceptance/evidence | Risk/owner decision |
|---|---|---|---|---|
| SDK-G0 | Execution readiness | P10 | Signed baseline v1.0, approved scope and language/runtime, threat model and source policy, test/quality targets, owner authorized local implementation; no live provider keys | D04–D13, D15–D18, R01/R15; no approved release |
| SDK-G1 | Foundation contracts and policy | G0 | W1 tests, schema/adapter contract, explicit context and deny-by-default, synthetic harness, redaction and versioning; reviewed evidence each feature | Scope/authorization, R02/R04/R08 |
| SDK-G2 | Offline file parsing | G1 | Approved parser dependency licenses, synthetic FIT/GPX/TCX/CSV/JSON fixtures for enabled formats, parser abuse tests, no network; accept only formats in approved scope | D11, R03/R06/R10 |
| SDK-G3 | Canonical metrics and normalization | G1/G2 as applicable | Running and approved W2 metrics validate units/time/provenance, unknown values; later W3 separate owner scope; no unsupported/clinical claims | D17, R08/R11 |
| SDK-G4 | Offline sync and durability | G1/G2/G3 | Manual/import checkpoints, fake durable ack failure/replay, conservative dedup/conflict, cancellation and scoped status | D12/D13, R04/R07 |
| SDK-G5 | Security/privacy conformance | G1–G4 | Full negative policy/AI/retention/revocation/delete/audit test and consumer contract proof, third-party dependency/license scan, privacy review | D08/D12/D13/D14, R02–R05 |
| SDK-G6 | Offline release readiness | G1–G5 | W1/W2 approved subset evidence, compatibility, docs/samples, synthetic fixture scan, reproducible pack/install dry run and artifact checksums; independent review | D06/D16/D18, R03/R10/R12 |
| SDK-G7 | Optional approved cloud provider lifecycle | G1/G5/G6 and explicit per-source approval | Specific provider legal/terms and entitlements, registry capability, mock + approved sandbox, OAuth/scopes/retention/revoke, sync proof. Held 002/007 excluded unless separately reconsidered | D09/D10, R01/R09 |
| SDK-G8 | Optional native bridges | G1/G5/G6 and per-platform gate | Device/app rights, permissions, supported matrix, native testing and canonical handoff, app/vendor rights | D19, R17 |
| SDK-G9 | Package distribution/public release | G6 plus G7/G8 only if included | Owner authorizes exact version/tag/digest and included scope after release-quality gates, license/NOTICE/SBOM, registry identity/provenance, install smoke and rollback | D06/D16/D18, R10/R12; no bundled conditional provider without proof |
| SDK-G10 | Consumer adoption | G9 | Pin accepted version, synthetic end-to-end scoped integration, product feature mapping, independent product acceptance, rollback and MCP disclosure deny tests | D14/D20, R02/R13 |

G7/G8 are optional conditional execution phases, not prerequisites to a file-first release if their scope is explicitly excluded from that release. Revisit G9 for each separately approved expansion. Every gate has explicit owner approval ledger; acceptance may be conditional only with documented limitations and evidence. No gate deemed complete or advanced by this draft. 
