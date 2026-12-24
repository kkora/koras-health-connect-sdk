# SDK-EXE-001 — Dependency-ordered implementation roadmap

All waves proposed, not authorized. No production implementation or package publication in planning. Wave ordering expresses technical prerequisites, not permission to execute.

| Wave | Features | Outcome | Release recommendation | Gate |
|---|---:|---|---|---|
| W1 | 33 | Contract, model, policy and SDK core/simulator foundation | File-first MVP candidate | G1 |
| W2 | 19 | Offline formats, running and supported source fields, manual import/checkpoints, dedup/conflict and developer samples/compatibility | File-first MVP candidate | G2–G6 in gated slices |
| W3 | 19 | Additional sports and reported wellness data/metrics | Later, after approved file-first validation | G3 optional expanded scope |
| W4 | 21 | OAuth/connection lifecycle, cloud sync primitives, permitted provider adapters; includes 002 and 007 policy holds | Separate conditional provider release | G7, only approved per-source subsets |
| W5 | 3 | HealthKit, Android Health Connect, Samsung bridge | Separate native release | G8 |

Proposed MVP = 52, conditional/later = 43 (including 2 unresolved provider-policy holds). No approved scope or release date yet. Actual topological order in `planning/topological-order.txt`; every feature has machine-readable dependencies; no dependency points to a later wave. Split W2 after W1 into parser readiness, normalization and sync/quality sub-batches while respecting DAG. W3 can follow MVP as a separately approved scope; W4 work decomposed into generic authentication/connection prerequisites and per-provider gated slices. W5 on-device bridge may proceed in parallel with separately approved W4 scope only when shared prerequisites are complete and no unauthorized data access occurs. 

## Proposed first implementation proof
One offline vertical slice: initialize SDK with synthetic provider → scoped context/consent/source policy → bounded page or authorized synthetic file → canonical running record with normalized time/units and provenance → consumer fake durable acknowledgment → idempotent checkpoint/replay → redacted diagnostics. Verify denied consent, malformed file, cancellation, persistence failure, cross-tenant and AI/location denial. Do not claim all 52 are complete from this slice; remaining planned tests and owner acceptance required.

## Development batches
- B0 planning approval and environment readiness; no provider credentials.
- B1 contract roots, scoped identity, errors, models, units/time/provenance, policies and audited interfaces.
- B2 adapter registry/config, synthetic provider and contract harness.
- B3 offline parser dependencies and approved synthetic inputs; canonical running/HR/location/energy/lap samples.
- B4 manual/history import, bounded retry, checkpoint/ack, dedup/conflict; full privacy negative tests.
- B5 examples/docs, compatibility, release rehearsal and independent review.
- B6 optional expanded sports/metrics (only separately approved).
- B7 cloud connection/sync foundation then per approved provider slice; held sources not implemented.
- B8 native bridges independent entitlement and test proof.
- B9 separately approved release candidate/package publication and private adoption evidence.

Acceptance is per-feature, per gate, exact evidence not batch size. No scheduled activation, release, commercial rights or estimates promised.
