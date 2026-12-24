# SDK-ARC-004 — Proposed data, adapter and persistence contracts

Conceptual contracts, not implemented. Versioned JSON schema + typed public API pending SDK-D05/12. Do not create proprietary data or expose raw source payloads.

| Contract | Required semantics |
|---|---|
| RequestContext | Explicit tenant scope, consumer-authenticated subject, connection/source ID, purpose, allowed destination, operation correlation ID; no global account state |
| ConsentGrant | Versioned grant ID bound to context, permitted types/purposes/destination/scopes, expiration, provenance/issuer and revocation state; consumer verifies trust |
| SourcePolicy | Source ID, policy version, reviewed allowed processing/types/purpose/destinations, source/AI/export/retention/deletion/redistribution requirements, expiry and approval evidence reference |
| CapabilityDescriptor | Candidate/approved/disabled state, API/bridge version, authorized types, operations and history window, constraints; unknown not inferred |
| ProviderAdapter | Declare capabilities, scoped read page or parse authorized file; source-specific capabilities; no direct bypass of facade policy; bounded async/sync cancellation and typed status |
| CanonicalEnvelope | schema_version, record_type, scoped record_id, source_namespace, source_record_id/version, event/observation start/end/time, original time zone or unknown, original units + normalized values, quality flags, permitted source extensions, provenance and policy/consent reference |
| Activity | Source sport, timing and duration, distance if supplied, related workout reference; no computed coaching |
| Wellness | Metric type, value or missing/evidence quality, canonical unit, source unit/method/window or unknown; samples vs aggregates separate |
| Sleep | Session interval and reported stages/segments; unknown stages preserved; no inferred stages |
| Workout | Parent/leg/lap/sample hierarchy; optional sensors/routes; precise location sensitive |
| BodyMeasurement | Metric kind, value and unit, measured time/context and source/method |
| SyncPage | Scoped bounded record list, continuation/cursor (opaque), partial/complete state, typed diagnostics; never encode health or tokens in loggable cursor |
| Checkpoint | Scoped source/subject/tenant/connection/query fingerprint, cursor and version, committed position/time; concurrency token |
| DurableAck | Scope, accepted record IDs/count, persisted version/checkpoint candidate, explicit success/failure/correlation; consumer guarantees staging+ack semantics; no progress on absent or invalid ack |
| AuditEvent | Action/type/outcome, policy version, safe correlation, time and error class; no raw data, tokens, GPS or user identifiers by default |
| Error | Stable category/code, retryability/retry-after where applicable, safe message, correlation; protected cause stays out of public logging |

Units: propose distance m, speed m/s, altitude m, mass kg, heart rate bpm, energy kJ or explicitly canonical kcal (owner choice; original unit retained), HRV ms with method, SpO2 %, respiratory rate breaths/min, power W; cadence semantic type required; time UTC with original offset/timezone if known. Never guess time zone or substitute zero for missing. Validation is structural and data quality—not medical assessment. Source-specific scores (training load, readiness, stress) preserve scale, source and method; no cross-provider equivalence.

Record identity: scoped provider namespace + stable provider record ID/version when permitted; offline file import fingerprint + stable record locator; consumer binds to subject/tenant, not email or name. Distinguish exact idempotent replay from probabilistic matching; no destructive merge by default. Deduplication cannot cross tenant/subject. Keep conflict/lineage and explicit resolution reason.

Policy evaluation is a dedicated intersection of trusted context, source policy, user grant, operation/field and destination; no allowed decision on missing information. Evaluate before adapter access and before normalized output/AI export; check revocation before checkpoint commit. Consumer must prevent raw-data bypass outside library interfaces. 
