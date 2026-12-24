# KORAS Health Connect SDK — Master Planning Package

**Version:** 0.1 — proposed, pending owner review (target approved baseline v1.0)  
**Repository:** [kkora/koras-health-connect-sdk](https://github.com/kkora/koras-health-connect-sdk) • Public • Apache-2.0  
**Prepared:** 2026-12-24 • Planning only; NOT for remote publishing without explicit approval

This package establishes the architecture, governance, 95 individually specified SDK features, dependency-based implementation roadmap, evidence/test contract, distribution and consumer adoption plan for a standalone health and fitness SDK. It contains no implemented SDK, no published package, no credentials, no real health data and no private product implementation.

## Read in order

1. [Master plan](docs/governance/master-plan.md), [document register](docs/governance/document-register.md), [owner decisions](docs/governance/owner-decisions.md)
2. [Discovery and provider feasibility](docs/discovery/provider-feasibility.md), [provider policy matrix](docs/discovery/provider-policy-matrix.md)
3. [Feature inventory](docs/features/feature-inventory.md) and individual feature specs in `docs/features/specs/`; [traceability](planning/traceability.csv)
4. [Architecture](docs/architecture/solution-architecture.md), [technology options](docs/architecture/technology-selection.md), [repository layout](docs/architecture/repository-layout.md), [data and adapter contracts](docs/architecture/data-contract.md)
5. [Security/privacy](docs/security/security-privacy.md), [threat model](docs/security/threat-model.md), [testing](docs/testing/test-strategy.md), [quality gates](docs/testing/quality-gates.md)
6. [Implementation roadmap](docs/execution/implementation-roadmap.md), [planning and execution gates](docs/execution/gate-register.md), [release and adoption](docs/distribution/release-plan.md), [MCP and private product boundary](docs/adoption/adoption-and-mcp.md)
7. [Risk register](docs/governance/risk-register.md) and [validation](planning/validation-report.md).

All 95 features retain original IDs/names. The public repository already exists; the planning files here are a proposed local package. The proposed first release is file-first, offline and synthetic; live providers and mobile bridges are not enabled or authorized. No scope disposition is owner-approved solely because it is recorded here. Use the owner-decision and gate registers to record a formal approval before advancing.

## Intended repository treatment

After review and explicit approval to publish planning material to the public repository, prepare one docs-only branch/PR or owner-reviewed equivalent. Preserve the existing Apache-2.0 LICENSE; avoid secret/internal material and keep contributor/authentication identity strictly `kkora`. No automated co-author trailers. Do not modify repository settings, accept third-party terms, register provider applications or publish packages.
