# SDK-IMP-002 — Planning baseline reconciliation

Review of planning package v0.1 for contradictions, gaps, security issues, impractical criteria and sequencing.
Each item is resolved by an engineering decision (ADR or technical decision) or carried as an open owner item.
Original documents are not rewritten; this register is the correction layer.

| # | Finding | Type | Resolution |
|---|---|---|---|
| PR-01 | `validate_plan.py` is not portable (locale encoding, Windows path separators) and scans `.git/` and the pre-existing `LICENSE` | Tooling defect; `LICENSE` missing from the register | `LICENSE` registered on 2026-12-26, and with it the unmodified validator passes on macOS and Linux. Validator preserved unchanged; `tooling/validate_baseline.py` runs it on a clean baseline export with an explicitly labelled portability-neutralized copy. See [baseline-evidence.md](baseline-evidence.md) |
| PR-02 | The validator asserts planning-only facts (no `src/`, all NOT_STARTED) that become false once implementation starts | Contradiction with execution | Baseline checks run only against `d16e931`; new `tooling/validate_implementation.py` validates the implementation (ADR-013) |
| PR-03 | SDK-G0 requires a signed baseline v1.0 before any execution | Procedural gap | Owner's standing authorization covers local engineering only ([standing-authorization.md](standing-authorization.md)); signed v1.0 remains open, so G0 is recorded as *partially satisfied* |
| PR-04 | Canonical energy unit left open (kJ or kcal) | Missing decision | Canonical kcal; original unit always retained (ADR-004) |
| PR-05 | HC-SDK-012 requires FIT library licence review (SDK-D11) that has not occurred | External prerequisite | Bounded FIT decoder written from the publicly described binary protocol, no vendor SDK or binaries; distribution readiness BLOCKED until D11 review (ADR-006) |
| PR-06 | HC-SDK-015 acceptance includes formula-safe export, which belongs to HC-SDK-081 (W1) | Sequencing | Shared formula-safe writer implemented in 081 and reused by 015 |
| PR-07 | W3 data features (swim lengths, strength sets, multisport legs, score scales, HRV methods) need fields in the W1 unified schemas; adding them later would be a breaking schema change | Sequencing / compatibility | W1 schemas (061–065) include these optional structures; W3 features add vocabulary, validation rules, mappers and tests |
| PR-08 | Change-control status model has only NOT_STARTED / NOT_ACCEPTED | Gap | Five-dimension status vocabulary in [README.md](README.md); separate register |
| PR-09 | HC-SDK-053 requires provider signature verification, but no provider webhook scheme is verified | External prerequisite | Generic HMAC-SHA256 timestamped verifier with pluggable schemes; provider schemes listed as blocked |
| PR-10 | HC-SDK-080 requires "no user identifiers by default" yet T-HC-SDK-080 requires cross-context event filtering | Tension | Audit events carry a keyed pseudonymous scope reference (HMAC with a consumer key), never raw IDs (ADR-014) |
| PR-11 | HC-SDK-082 requires that callers "cannot bypass by using adapter directly through public API" — unenforceable by convention alone | Security gap | Adapters receive an `AuthorizedReadRequest` sealed by the policy engine; `BaseProviderAdapter` verifies the seal before reading (ADR-005) |
| PR-12 | HC-SDK-072 must avoid custom cryptography but no reference encrypted store is named | Gap | Optional `crypto` extra uses `cryptography` AES-256-GCM (`AesGcmVault`); in-memory test vault is refused in production mode |
| PR-13 | Provider adapters (001, 005, 006, 008, 009, 011) have dependencies on W4 auth/sync, but no provider has a verified agreement, sandbox or approved field matrix | External prerequisite | Generic declarative cloud adapter framework, catalog entries in DISABLED state, mock-transport tests; provider-specific endpoint mappings BLOCKED_EXTERNAL_PERMISSION (ADR-010) |
| PR-14 | W5 bridges require Swift/Kotlin toolchains and devices that are not available | Environment | Swift/Kotlin bridge contract sources plus a tested Python handoff receiver; native build BLOCKED_ENVIRONMENT (ADR-011). Update 2026-12-25: toolchains available and bridges compiled; physical devices still outstanding. Update 2026-12-26: Health Connect passed a manual phone test; HealthKit and Samsung still outstanding |
| PR-15 | Test strategy has no reference HTTP surface, but the owner requires a Postman collection | Scope addition (non-feature) | Optional reference API under `samples/reference_api/` exercising real SDK code; no new feature IDs (ADR-012) |
| PR-16 | Reference timezone database on Windows: `zoneinfo` needs `tzdata` | Environment | `tzdata` declared as a dependency (ADR-002) |
| PR-17 | HC-SDK-045 tests reference GPX/TCX mapping but its graph dependencies omit 013/014 | Graph gap | Topological order already places 045 after 013/014; cross-feature tests added after both exist. Graph unchanged |
| PR-18 | Coverage and performance thresholds deferred to "after baseline" | Missing values | Thresholds set from the measured baseline and recorded in [technical-decisions.md](technical-decisions.md) |
