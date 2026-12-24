# SDK-TST-002 — Quality gate and acceptance evidence contract

| Quality gate | Mandatory evidence |
|---|---|
| Planning readiness | Exact 95 IDs/names, dependency DAG, valid document/register links, mapped scopes and tests, provider holds and approvals visible, no private contents or implementation |
| Implementation batch | Approved scope/feature IDs; diff + exact version; relevant unit/contract/security and selected regression; no unresolved applicable critical/high blocker; defects tracked |
| File-first offline conformance | Network disabled end-to-end synthetic/file pipeline; malformed/oversized files rejected; no real data; durable ack/replay; privacy/authorization negative tests; approved parser licenses |
| Provider activation | Primary terms/entitlement and public SDK rights approved per source, scope/purpose and retention/AI matrix, approved sandbox contract, negative capability tests. No blanket approval |
| Mobile | Native device/OS/app permissions, consent revoke and handoff test, publisher rights and supported platform matrix |
| Release candidate | Full approved suite, compatibility, clean pack/install, artifact digests and source commit/build provenance, license/SBOM/security review, no credentials/health data, owner explicit publication approval |
| Consumer adoption | Approved pinned package and contract version, synthetic conformance through consumer policy/persistence/audit, private product gates and separate owner acceptance |

Proposed minimum quality targets: all mandatory tests passing and evidence available; zero known applicable unresolved critical/high security/privacy vulnerabilities before release; provider permissions never treated as waivable through test success. Coverage threshold and performance budgets approved at G0 after baseline; no current metrics invented. Distinguish executed tests from planned test IDs. 
