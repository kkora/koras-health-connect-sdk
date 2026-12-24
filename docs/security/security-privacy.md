# SDK-SEC-001 — SDK security and privacy specification

Status: proposed controls; no compliance certification or guarantee. Consumer health-data laws and provider contracts depend on business context, role, region and data flow; qualified review is a prerequisite to release/activation.

**Data minimization**: collect only scoped approved fields; opt out by default for precise route, raw samples, source extension, identity data and AI. No real health records, names, secrets, API outputs or vendor-restricted examples in public code, issues, tests, crash logs or packages. Synthetic data must be fabricated, not anonymized real records.

**Authorization**: explicit trusted context, consent/data-type/purpose/destination, current provider rights, source policy and field classification; enforce before calls and output. Missing/unknown/revoked/expired deny. AI disclosure requires additional per-source, user consent and destination/purpose allow decision; MCP is never a special bypass. Consumer independently authorizes and enforces tenant isolation at storage/endpoints.

**Credentials**: future OAuth official maintained client, least scope, exact redirect, state/PKCE as applicable, safe refresh concurrency; no plaintext default or embedded secret. Consumer-injected secure vault bound by tenant/subject/connection. No token passthrough to unrelated services; secret rotation/revoke, error redaction, never log token/value or export credentials. No live credentials acquired in planning or offline release.

**Persistence/retention**: SDK provides versioned consent, source retention decisions, encrypted-store interfaces, scoped audit/delete hooks and durable acknowledgments. Consumer is responsible for lawful basis, encryption at rest/in transit, key management, access control, retention schedules/backups, breach handling and deletion execution. Do not assert deletion success or privacy regulation compliance without consumer evidence. 
**File safety**: bounded bytes, records, nesting, parse time; offline parsing, reject external entities/DTD, no arbitrary filesystem paths, inspect file type rather than just extension, sandbox fixtures, safe export formula treatment. Review parser/vendor format license and security; never ship restricted SDK binaries or samples.

**Observability**: optional telemetry off by default; allowlisted fields, low cardinality, correlation without raw health data, tokens, precise locations or identifying attributes. Audit minimal purpose/outcome/policy version with injected restricted sink; audit policy failures handled fail-closed where evidence mandatory. Retry/timeout/cancellation resource limits.

**Developer safety**: dependency pin/scan, lockfiles, SBOM/license audit, artifact reproducibility, signed provenance when configured, secret scanning, least privilege releases and no public credentials. Security issue handling via private reporting channel to owner; do not publish raw incident or user data. 
