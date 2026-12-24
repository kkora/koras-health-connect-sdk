# KORAS Health Connect SDK

A standalone, independently versioned developer SDK for controlled import, normalization and read-oriented synchronization of health and fitness data, built on portable typed data contracts, provenance tracking and source-aware policy enforcement.

> **Status: planning.** This repository contains the proposed planning package (v0.1, pending owner review; target baseline v1.0). There is no SDK implementation, published package, credentials or real health data here yet. Nothing in these documents is an approved scope, release or provider activation until it is recorded in the [owner decisions](docs/governance/owner-decisions.md) and [gate register](docs/execution/gate-register.md).

## What the SDK will do

- **Canonical data contracts**: typed models with normalized units, time and provenance.
- **File-first import**: parse permitted offline export formats into canonical records.
- **Policy and consent controls**: scoped identity, source policies, privacy-safe diagnostics.
- **Safe sync primitives**: bounded paging, idempotent checkpoints, replay, dedup and conflict handling.
- **Adapter contracts**: a registry and synthetic provider for testing; live providers and native bridges come later, each behind its own gate.

**Out of scope:** diagnosis, treatment or coaching algorithms; hosted storage, schedulers, billing; writing to provider platforms; MCP dependencies inside the SDK. The consuming product owns storage, consent issuance, audit retention and UX.

## Roadmap at a glance

95 features in 7 domains, split into dependency-ordered waves (all proposed, none authorized):

| Wave | Features | Focus | Release |
| --- | ---: | --- | --- |
| W1 | 33 | Contracts, models, policy, SDK core, simulator | File-first MVP candidate |
| W2 | 19 | Offline formats, manual import, checkpoints, dedup, samples | File-first MVP candidate |
| W3 | 19 | Additional sports and wellness metrics | Later, separately approved |
| W4 | 21 | OAuth/connection lifecycle, cloud sync, provider adapters (2 policy holds) | Conditional provider release |
| W5 | 3 | Apple HealthKit, Android Health Connect, Samsung bridges | Separate native release |

Details: [implementation roadmap](docs/execution/implementation-roadmap.md) · [topological order](planning/topological-order.txt)

## Documentation

| Area | Documents |
| --- | --- |
| Governance | [Master plan](docs/governance/master-plan.md) · [Owner decisions](docs/governance/owner-decisions.md) · [Change control](docs/governance/change-control.md) · [Risk register](docs/governance/risk-register.md) · [Document register](docs/governance/document-register.md) · [Glossary](docs/governance/glossary.md) |
| Discovery | [Provider feasibility](docs/discovery/provider-feasibility.md) · [Provider policy matrix](docs/discovery/provider-policy-matrix.md) |
| Features | [Feature inventory](docs/features/feature-inventory.md) · [Specs (HC-SDK-001…095)](docs/features/specs/) · [Traceability](planning/traceability.csv) |
| Architecture | [Solution architecture](docs/architecture/solution-architecture.md) · [Technology selection](docs/architecture/technology-selection.md) · [Repository layout](docs/architecture/repository-layout.md) · [Data and adapter contracts](docs/architecture/data-contract.md) |
| Security | [Security and privacy](docs/security/security-privacy.md) · [Threat model](docs/security/threat-model.md) |
| Testing | [Test strategy](docs/testing/test-strategy.md) · [Quality gates](docs/testing/quality-gates.md) |
| Delivery | [Gate register](docs/execution/gate-register.md) · [Release plan](docs/distribution/release-plan.md) · [Adoption and MCP boundary](docs/adoption/adoption-and-mcp.md) |

New readers: start with the master plan, then the feature inventory and solution architecture.

## Validating the plan

`planning/` holds the machine-readable plan (`features.json`, dependencies, traceability) and `validate_plan.py`, a script that checks feature IDs, the dependency DAG, wave ordering and document register coverage. Its latest results are in [validation-report.md](planning/validation-report.md).

## Contributing workflow

- All development happens on the **`develop`** branch. `main` holds reviewed, approved baselines.
- Open pull requests against `develop`; merge `develop` into `main` only after owner review.
- Never commit secrets, credentials, real health data or private product material. Use synthetic fixtures only.
- Commits are authored as `kkora` only, with no automated co-author trailers.
- Do not change repository settings, accept third-party terms, register provider applications or publish packages without explicit owner approval.

## License

[Apache-2.0](LICENSE). The license covers this SDK's source only. It grants no rights to vendor SDKs, APIs, data or trademarks.
