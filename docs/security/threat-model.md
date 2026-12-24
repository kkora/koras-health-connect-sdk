# SDK-SEC-002 — Threat model (draft)

Trust boundaries: untrusted input files/API responses/native handoff; consumer authenticated identity/consent and storage interfaces; SDK local process (dependency execution and policy evaluation); consumer-controlled persistence and output; future authorized external network; public code/CI/package ecosystem. SDK cannot protect consumer storage/process outside contract.

| Threat | Boundary/control | Negative verification |
|---|---|---|
| Forged subject or tenant | Scope all identities and requests; consumer authenticates; deny inconsistent context | T-HC-SDK-071, T-HC-SDK-025 |
| Unauthorized provider or scope | Fail closed, source capability and signed/verified consent context, no implicit live requests | T-HC-SDK-022, T-HC-SDK-074, T-HC-SDK-082, T-HC-SDK-087 |
| AI disclosure of restricted health/GPS data | Separate destination/AI gate, allowlisted fields, redact location and extensions | T-HC-SDK-075, T-HC-SDK-076, T-HC-SDK-070 |
| Token leakage or concurrent refresh loss | Encrypted injected vault, no logs, serialized refresh, scoped revocation | T-HC-SDK-018, T-HC-SDK-017, T-HC-SDK-079 |
| Malicious FIT/XML/tabular input | Bound sizes/time/depth, reject DTD/entities, stream, sanitize export, no network | T-HC-SDK-012–015, T-HC-SDK-081 |
| Checkpoint advances before storage success | Durable ack + same-scope CAS, explicit replay semantics, conservative dedupe | T-HC-SDK-060, T-HC-SDK-051, T-HC-SDK-057 |
| Webhook forgery or replay | Verify approved source signatures/timestamp where supported; consumer gateway auth; nonce/idempotency | T-HC-SDK-053 |
| Data deletion falsely attested | Scoped idempotent consumer deletion receipts and partial failure status | T-HC-SDK-077, T-HC-SDK-078 |
| Tampered data/provenance | Schema validation and source version/lineage; explicit conflict; consumer integrity/storage | T-HC-SDK-068, T-HC-SDK-069, T-HC-SDK-058 |
| Dependency/supply-chain compromise | Lock and scan, license/SBOM, release approvals and artifact verification | Gate G6/G9 |
| Untrusted extension or implicit plugin execution | Explicit registration, contract compatibility, no dynamic load by default | T-HC-SDK-094 |
| Public CI contains health identifiers | Synthetic-only, secret/data scans and reviewer checks | Gate G2/G6; T-HC-SDK-090, T-HC-SDK-093 |

Threats must have reviewed impact/likelihood, mitigation, evidence and residual risk. Gate approvals require actual test and review evidence; this draft does not claim prevention demonstrated.
