# KORAS Health Connect SDK

A Python SDK for importing, normalizing and synchronizing health and fitness data under explicit consent and
source policy. It provides typed data contracts, provenance on every record and a fail-closed policy engine. It
runs fully offline by default.

> **Status: local implementation, not released.**
>
> - The code builds and installs from the locally built wheel, and the test suite passes locally and in hosted
>   CI (Windows, Linux, macOS; Python 3.12 and 3.13).
> - 83 of the 95 planned features are COMPLETE_LOCAL: implemented, with passing tests.
> - Nine features are blocked pending external permission: six provider integrations, the HealthKit and Health Connect
>   bridges, and FIT import (HC-SDK-012, licence). The Samsung Health bridge is blocked until it is tested on a
>   physical device and Samsung approves it.
> - **Strava (HC-SDK-002) and Oura (HC-SDK-007) are on policy hold** and cannot be activated by configuration.
> - Nothing is published and live provider access is off. Provider onboarding is owner-led; see
>   [provider onboarding](docs/guide/provider-onboarding/README.md).
>
> COMPLETE_LOCAL is not provider authorization, legal compliance, production readiness or formal acceptance.
> See the [feature register](docs/implementation/feature-register.md) and [known limitations](docs/implementation/known-limitations.md).

## What it does

- **Canonical contracts**: frozen Pydantic v2 models for activity, workouts, wellness, sleep, body and
  performance records, with normalized units, timezones and provenance. Every contract has a JSON Schema
  snapshot in [`schemas/v1`](schemas/v1).
- **Offline file import**: GPX, TCX, CSV with an explicit column mapping, and JSON. The importers enforce byte,
  record and element limits, use `defusedxml` for XML, and return typed errors. FIT files are recognised but
  refused, because FIT redistribution rights are unresolved
  ([licensing review](docs/implementation/fit-licensing.md)).
- **Policy and consent**: signed consent grants, narrow-only source policies and sealed access decisions. AI
  disclosure and export gates project out identifiers and location by default. The SDK also covers retention,
  revocation with cleanup tasks, deletion receipts and a pseudonymous audit trail.
- **Safe sync**: bounded paging, acknowledge-then-compare-and-set checkpoints, deduplication and retained
  conflicts. It adds retries with jitter and `Retry-After`, incremental sync with a lookback window, webhook
  verification, schedule leases and windowed backfill.
- **Connections**: OAuth 2.0 with PKCE over an injected transport, which defaults to one that refuses all
  network access. Tokens live in an encrypted store with compare-and-set rotation. Reconnection and upstream
  revocation are policy-gated.
- **Native bridge contract**: a signed, replay-protected handoff envelope for HealthKit, Health Connect and
  Samsung Health, with a Python receiver. The [Swift and Kotlin bridges](mobile/README.md) are tested in a simulator
  and an emulator. Health Connect and HealthKit have also passed manual phone tests
  ([Android](docs/implementation/android-device-test.md), [iPhone](docs/implementation/iphone-device-test.md)). The Samsung part has never run against Samsung's SDK.

**Out of scope:** diagnosis, treatment or coaching algorithms; hosted storage, schedulers or billing; writing to
provider platforms; MCP or AI-SDK dependencies in the core package. Your product owns storage, consent issuance,
audit retention and the user experience.

## Quick start (offline, synthetic data)

```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .                                     # or the wheel built by tooling/release_check.py
python samples/synthetic_provider/sync_and_revoke.py
```

Then read [Getting started](docs/guide/getting-started.md). Its code blocks run offline and are tested. The
[developer guide](docs/guide/README.md) covers configuration, consent and policy, file import, synchronization,
privacy and AI disclosure, providers, adoption, versioning, errors and the API reference.

To explore the SDK over HTTP, run the [local reference API](samples/reference_api/README.md). It binds to
loopback only, uses synthetic data, and ships an OpenAPI spec and a Postman collection.

## Development

```bash
pip install -e . --group dev                 # pip >= 25.1
pytest                                       # full suite; non-loopback sockets are blocked
ruff check src tests tooling samples && ruff format --check src tests tooling samples
mypy src                                     # strict
python tooling/validate_implementation.py    # implementation conformance
python tooling/validate_baseline.py          # the preserved planning validator, unmodified
python tooling/release_check.py              # build, clean install, smoke test, SBOM, checksums (no publish)
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow and [SECURITY.md](SECURITY.md) for reporting
vulnerabilities. The [privacy policy](docs/legal/privacy-policy.md) (draft, not yet in effect) covers the
owner-operated KORAS Health Connect Dev application; the SDK itself sends no data to Koras Technologies LLC.
CI is defined in [`.github/workflows/ci.yml`](.github/workflows/ci.yml) and has read-only
permissions and no publish step.

## Implementation records

| Record | Where |
| --- | --- |
| Implementation plan, status vocabulary, ADRs | [docs/implementation/](docs/implementation/README.md) |
| Feature register (generated from executed tests) | [feature-register.md](docs/implementation/feature-register.md) · [feature-status.json](planning/implementation/feature-status.json) |
| Provider compliance matrix | [provider-compliance-matrix.md](docs/implementation/provider-compliance-matrix.md) |
| Provider onboarding (owner-led, for the 12 outstanding features) | [docs/guide/provider-onboarding/](docs/guide/provider-onboarding/README.md) |
| Review findings and dispositions | [review-log.md](docs/implementation/review-log.md) |
| Postman/Newman run | [postman-report.md](docs/implementation/postman-report.md) |
| Known limitations and risks | [known-limitations.md](docs/implementation/known-limitations.md) · [risk-register.md](docs/implementation/risk-register.md) |
| Privacy policy and data governance (draft, pending owner verification) | [privacy policy](docs/legal/privacy-policy.md) · [docs/legal/](docs/legal/README.md) |

## Planning baseline

The original planning package is preserved unchanged:

- Governance: [master plan](docs/governance/master-plan.md), [owner decisions](docs/governance/owner-decisions.md).
- Features: [feature inventory](docs/features/feature-inventory.md), [specs (HC-SDK-001…095)](docs/features/specs/).
  Each spec now ends with a generated implementation record.
- Architecture: [solution architecture](docs/architecture/solution-architecture.md).
- Security and testing: [security and privacy](docs/security/security-privacy.md), [threat model](docs/security/threat-model.md),
  [test strategy](docs/testing/test-strategy.md).
- Delivery: [gate register](docs/execution/gate-register.md), [release plan](docs/distribution/release-plan.md).

`planning/validate_plan.py` and its inputs are byte-identical to the baseline commit, which the conformance
validator checks.

## License

[Apache-2.0](LICENSE). The licence covers this SDK's source only. It grants no rights to vendor SDKs, APIs,
data or trademarks.
