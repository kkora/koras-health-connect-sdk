# SDK-TST-001 — Testing architecture and feature traceability

Each feature specification contains `REQ-HC-SDK-xxx`, `T-HC-SDK-xxx`, proposed acceptance assertions and evidence ID. No test run or coverage claimed; implementation begins only after planning approval. Synthetic-first; never use real health data in public CI.

## Test layers
1. Static: format/lint/type, architecture dependency rules, schema validity, documentation links, metadata and license inventory.
2. Unit/property: models, units/time/DST, context, policy, error/retry, provenance, parsers, checkpoint state and dedup/conflict. Golden synthetic format fixtures with origin/provenance.
3. Contract: all adapter capabilities, scoped context, denied call, typed errors, page/cursor, retries, version, cancellation, source field/quality, no sensitive logs. Intentionally nonconforming adapters must fail.
4. Integration: offline file -> policy -> canonical validation -> fake scoped storage ack -> checkpoint, repeated import/replay and cancellation; no internet. Multi-source exact duplicates and conservative conflicts. Consumer-facing fake vault/audit/delete adapters test explicit failure.
5. Security: adversarial scope, missing/revoked grants, policy outage, direct adapter bypass, unknown source, restricted AI disclosure, file attack, resource limits, path traversal, XXE, CSV formula risks, secret/health log redaction and malicious adapter registration. Fail on privacy bypass or real fixture data.
6. Compatibility: public API snapshot, versioned JSON schema serialization, backwards-compatible change tests, upgrade examples, package install in clean env. Supported runtime OS matrix only advertised after passing.
7. Provider/mobiles: separate explicit approval, fake adapter contract suite first; official sandbox/device fixture access only after legal and owner gate. No live calls in ordinary PR/CI. Store provider-specific credential/evidence privately.
8. Consumer acceptance: version-pin, integration across authorization/storage/audit boundaries using synthetic data; verify private product acceptance separately.

## CI policy (proposed, no workflow enabled)
PR: dependency-scoped unit/contract/security tests, docs/schema lint, secret/license scan, dependency lock/architecture checks. All required checks retained; unknown changes default to full set. Protected release: entire approved feature suite + security/compatibility/pack-install/reproducibility/SBOM/notice review; provider test suite conditional authorization separate from routine CI. Runtime/OS matrix recorded; benchmark expectations set after pilot baselining rather than fabricate thresholds. No automatically published artifacts. 
