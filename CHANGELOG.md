# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [Semantic Versioning](https://semver.org) (see [docs/guide/versioning.md](docs/guide/versioning.md)).

## [Unreleased]

First local implementation of the SDK (version `0.1.0`, schema version `1.0.0`) on branch
`feat/sdk-end-to-end-implementation`. Nothing is published. Status per feature is in the
[feature register](docs/implementation/feature-register.md).

### Added

- **Contracts and core:**
  - frozen Pydantic v2 models for activity, workout, wellness, sleep, body and performance records, with
    provenance, normalized units and timezones, and quality status;
  - JSON Schema snapshots;
  - typed, value-free errors;
  - configuration, clock and cancellation;
  - an adapter registry, contract versioning and extension namespaces.
- **Privacy and policy:**
  - tenant and subject isolation;
  - data classification;
  - signed consent grants and narrow-only source policies;
  - a fail-closed policy engine with sealed decisions;
  - an AES-256-GCM reference vault;
  - AI disclosure and export gates with identifier-free projections;
  - retention, revocation with cleanup tasks, deletion receipts, a pseudonymous audit trail and portability.
- **Offline import:**
  - GPX, TCX, CSV with column mappings, and JSON; FIT files are recognised and refused pending the FIT licence review;
  - resource limits and sample sanitization.
- **Normalization:** sport mapping, metric rules, plausible ranges and comparability checks for the Wave 3 metrics.
- **Synchronization:**
  - acknowledge-then-compare-and-set checkpoints;
  - deduplication and retained conflicts;
  - retries with jitter and `Retry-After`;
  - incremental sync with a lookback window, plus audited resets;
  - webhook verification, schedule leases and windowed backfill with history and quota limits.
- **Connections:**
  - OAuth 2.0 with PKCE over an injected transport (network refused by default);
  - an encrypted token store with compare-and-set rotation and a refresh-on-401 token provider;
  - account mapping, connection health, policy-gated reconnection and upstream revocation.
- **Providers:**
  - a catalog for HC-SDK-001…011, all blocked or on policy hold;
  - a synthetic simulator;
  - a generic approved-cloud adapter, exercised only against a fabricated provider.
- **Native bridge contract:** a signed, replay-protected handoff envelope with a Python receiver, plus
  Swift and Kotlin sources.
- **Native bridges:**
  - the Swift and Kotlin bridges compile and read synthetic data from HealthKit (simulator) and Health Connect (emulator).
    Both are also tested on one physical phone each, by hand; no Apple Watch was tested;
  - the Android bridge can read the phone's own records, such as steps, once the user chooses that, and says why a page
    is empty (`ReadStatus`);
  - Android change tracking (`ChangeTracking`) keeps types, sources and connections apart and reports deletions only for
    records it delivered. `HandoffResult.deletes` applies the same limits on the receiver. Tracking older than 29 days is
    not trusted, because Android drops changes after 30;
  - the Android bridge reports the history and background permissions (`scopes`), and a read refused in the background as
    `BACKGROUND_NOT_ALLOWED`;
  - on iOS, the user selects sources by exact identity (`discoverSources`), only those are queried, and `ChangeTracking` follows
    additions and deletions. Records measured by Apple devices carry the origin label `com.apple.health.source-…`. The receiver
    must allow `com.apple.health.source` for them; `com.apple.health` now admits only values typed into the Health app;
  - test apps for iOS and Android, and `tooling/native_checks.py` to build and test everything;
  - heart rate variability, VO2 max and active energy.
- **Origin policy (ADR-015):** handoff version 1.1 names the app that wrote each record. The receiver refuses records
  unless that app is in `allowed_origins`, which is empty by default. Version 1.0 envelopes still parse, but their records
  are refused.
- **Developer experience:**
  - a developer guide and generated API reference;
  - samples, including a loopback-only reference API with an OpenAPI spec, a Postman v2.1 collection and a
    Newman runner;
  - a contract test suite for adapters.
- **Tooling:**
  - an implementation conformance validator and a baseline harness for the preserved planning validator;
  - registers generated from JUnit evidence;
  - coverage gates;
  - a secret scan;
  - a release check (build, clean install, smoke test, SBOM, checksums);
  - a read-only CI workflow.

### Security

- Strava (HC-SDK-002) and Oura (HC-SDK-007) remain on policy hold, enforced in code for every ID starting with
  their names.
- Findings from independent reviews after each wave, and from automated reviews, were fixed with regression tests.
  See the [review log](docs/implementation/review-log.md).
