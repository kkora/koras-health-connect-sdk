# SDK-GOV-003 — Risk register

| ID | Risk | Severity | Mitigation / evidence needed | Owner / review gate |
|---|---|---|---|---|
| R01 | Source access or redistribution not permitted | Critical | Per-provider legal/entitlement/provider policy record; disable all live adapters until approved | Owner/legal, G7 |
| R02 | Restricted data forwarded to AI | Critical | Denied-by-default source + consent + purpose + destination + field policy, direct adapter bypass tests | Security/owner, G1/G5 |
| R03 | Real health data, route or token leaked in public repo/CI | Critical | Synthetic-only fixtures, secret/data scan, redacted output, review public subset | Security/owner, P10/G6 |
| R04 | Cross-user/tenant data collision | Critical | Explicit context + scoped IDs/checkpoints, negative two-user/tenant tests, consumer integration tests | Architecture/security, G1/G5/G10 |
| R05 | Cannot verify durable delete or retention in SDK | High | Consumer persistence acknowledgments, fail-closed read, audit receipts; never claim end-to-end completion without evidence | Owner/security, G5/G10 |
| R06 | File attack (resource exhaustion, XML entities, malformed binary/CSV) | High | Bounded parsers, network disabled, safe XML and golden/fuzz fixtures, dependency review | Engineering, G2/G6 |
| R07 | Deduplication or cursor loss deletes data or skips pages | High | Exact source IDs, conservative candidates, ack-after-durable-write, replay/fault tests | Engineering, G4 |
| R08 | Unit/zone/metric semantic errors | High | Canonical source provenance, typed units, unknown flags, DST and conversion property tests | Architecture, G1/G3 |
| R09 | Third-party terms change, provider endpoints or versions migrate | High | Timestamped primary-source verification and policy version, expiring approvals, fail closed; no shadow routes | Owner/legal, G7 ongoing |
| R10 | Public repo license incompatible with library/vendor package | High | License inventory, NOTICE/attribution, SBOM, review before build/release | Owner/legal, G6/G9 |
| R11 | SDK falsely claims medical, clinical or analytic functionality | High | Scope limits and source-provided metrics only, no diagnosis or predictions, docs review | Owner, P10/G6 |
| R12 | Package supply-chain compromise | High | Pinned verified dependencies, isolated builds, trusted publishing, artifact checksums/provenance, rollback | Security, G6/G9 |
| R13 | Divergent private product SDK fork | Medium | Pinned packages, conformance, feedback through reviewed public SDK change proposals without private data | Owner, G10 |
| R14 | Over-engineering multilingual packages or scope creep | Medium | Single-language pilot with portable schema, incremental bridge decisions and change control | Architecture, P3/P6 |
| R15 | Git contributor identity not verified by connector | High | Do not commit while identity unverifiable; verified user authorization; no bot attribution | Owner, P10 |
| R16 | Documentation drift/incomplete feature references | Medium | Machine-readable traceability, validation scripts, DAG and link checks | Planning, P10 |
| R17 | Mobile-specific entitlement/OS limitations | High | Supported devices, scoped permissions and independent app review; no server impersonation | Owner/legal, G8 |
| R18 | Public planning reveals private internal details | High | Confidentiality classification and owner clearance before repo writes; sanitized adoption contract only | Owner, P10 |

Severity is proposed, not final. Critical/high risks applicable to approved release scope must be resolved or have explicit, documented, evidence-backed owner acceptance before execution or release, except permission/privacy blockers cannot be waived by mere owner preference. No provider rights are assumed.
