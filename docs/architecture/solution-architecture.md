# SDK-ARC-002 — Solution architecture and dependency boundaries

Pending SDK-D04/05/06/12/13/14 approval. Architecture is transport- and host-independent.

```mermaid
flowchart LR
  F[Authorized offline files] --> A[File adapters]
  V[Synthetic provider] --> R[Adapter registry]
  P[Approved external provider] -. future .-> R
  M[Approved native bridge] -. future .-> R
  A --> R
  C[Consumer scoped context and consent] --> PE[Policy engine]
  R --> PE
  PE --> S[Scoped read and sync primitives]
  S --> N[Normalization and validation]
  N --> D[Canonical records + provenance]
  D --> O[Consumer persistence/export acknowledgment]
  O --> S
  S --> AU[Redacted audit and telemetry hooks]
  D --> U[Consumer UI or approved downstream use]
  PE -. explicit AI decision .-> U
```

## Components
- Contracts `abstractions`: typed versioned envelopes, identities, result/error/API surface, provider protocol, no adapters or infrastructure dependencies.
- `models` and `normalization`: canonical schemas, unit/time, provenance, quality/extension registry, source-specific fields not treated as equivalent.
- `privacy`: scoped context, sensitive classification, consumer-issued consent evaluation and source policies, fail-closed decision; field filtering, AI decision (no AI/MCP dependency), retention/revocation/deletion/audit/export hooks.
- `core`: validated configuration, explicit source registration, error propagation, safe lifecycle injection; registry candidates do not imply approved provider access.
- `file_import`: bounded offline parsers, no network. Synthetic test provider. Optional later vendor adapters under provider-specific access and license gate.
- `authentication`, `connections` (future): official authorized OAuth flows, consumer secret-store interface, scope and reconnect/revoke. No credential persistence by default.
- `synchronization`: scoped import/manual and future incremental/webhook/schedule primitives, retry limits, checkpoint/acknowledgment, dedup candidates and explicit conflicts. Consumer owns scheduling and transactions.
- `observability`: optional injected telemetry and audit sinks; redacted event shapes; no backend or user data by default.
- `mobile`: native on-device reads with per-platform authorization and only permitted handoff, later independent package/release.

## Dependency direction
Contracts and typed errors have no host/vendor dependencies. Models/normalization depend on contracts; policy engine evaluates structured contracts and context, not provider clients. Adapter protocol and registry depend on contracts/policy. Adapters implement protocol; may depend on approved SDK/HTTP dependencies only in isolated extras. Sync consumes abstract adapter/policy and acknowledgment interfaces, not concrete SaaS or database. Public consumer facade composes dependencies via injection. No circular package imports; unit/architecture tests assert no dependency on private systems, MCP, cloud service or provider module in core. Consumer owns trusted consent issuance and durable storage; library cannot enforce what a consumer does outside its public interfaces.

## Authorized data flow
1. Consumer binds tenant/subject/source/connection, consent grant and purpose, requested categories, destination. Reject missing context/unknown policy or expired source approval before adapter invocation.
2. Adapter receives scoped read request and approved capabilities, returns bounded page/record envelope. Offline file adapters read bytes only; future cloud adapter checks permissions/quotas, no unofficial endpoints.
3. Validate schema + units, normalize with source ID/record version, observed/source times, transformations, permissions and quality. Do not copy uncontrolled raw payloads.
4. Filter by current consent, field/source policy and requested destination; location, secrets and unknown extensions restrictive by default; AI disclosure separate and deny by default.
5. Consumer persists in scoped transaction, returns acknowledgment. Checkpoint advance only when acknowledged; replay safe across failures; exact identity dedupe and non-destructive cross-source candidates.
6. Audit and diagnostic events contain operation outcome, policy version, safe correlation and bounded counters; no raw health values, IDs, tokens or routes by default.
7. Revocation cancels future reads, rechecks downstream disclosure, blocks advancement for in-flight denied work and requests storage cleanup. SDK does not attest actual erasure without receiving verified consumer receipt.

## Nonfunctional constraints
Offline default; no implicit network, credentials or persistence. Explicit cancellation and bounded work, memory and retry. No clinical decisions/diagnosis. Stable contracts and backwards compatibility. Portable JSON schema. Prefer read-only provider operations. Data types are capabilities not promises. State/identity isolation, fail-closed policy, privacy controls and evidence must be testable independently.
