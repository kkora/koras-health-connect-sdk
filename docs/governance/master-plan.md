# SDK-GOV-001 — Master planning and product charter

Status: Proposed v0.1; owner approval required.

## Purpose and success
Provide an independently versioned, reusable developer SDK for controlled import, normalization and read-oriented synchronization of health/fitness data, including portable typed data contracts, provenance and source-aware policy enforcement. It serves the KORAS Health Connect consumer and third-party developers without a dependency on proprietary SaaS or an AI provider.

Success: all 95 IDs preserved, specification/acceptance/test traceability complete; safe offline reference flow demonstrated with synthetic and expressly permitted files; consistent canonical contracts; verified dependency isolation; clean install, documented use, reproducible tests, compatible redistribution and explicit approval of every release and provider activation. No unsupported capabilities marketed as shipped.

## Scope
- Original 95 features (7 domains), with proposed W1–W5 waves. W1+W2 = 52 proposed MVP candidates; W3 19 later expanded data; W4 21 remote connectivity/sync candidates (two policy holds); W5 3 mobile bridge candidates.
- Read-only provider connectivity for permitted sources, parsing and transformation, not writing to provider platforms. Healthcare diagnosis, treatment, predictive recovery/coaching algorithms, hosted storage, scheduler, customer management, billing, provider MCP aggregation and private product-specific business logic out of scope.
- SDK may expose optional consumer interfaces for secure storage, audit, transactional checkpoints, retention/deletion, explicit consent/policy and transport. The consumer remains responsible for end-to-end enforcement and applicable legal obligations.
- Third-party distribution applies to SDK source/package only; it does not convey rights to vendor SDKs, APIs, content, data, marks, third-party apps or private SaaS code.
- No real health data/credentials in public code, issues, samples, fixtures, telemetry, tests or CI.

## Source reconciliation
Original baseline: KORAS Health Connect SDK Feature Register v0.1 (Dec 24, 2026). Exact 95 IDs and feature names imported; ownership corrected to personal `kkora` (verified repository owner). Repo observed public with Apache-2.0 license and README on default main, admin/push access via connected GitHub. No writes undertaken in preparing this package. Earlier private product plan not treated as reviewed v1.0 or accepted gate evidence. Prior provider exclusions remain holds; reconcile against private approved register before adoption, without exposing that register publicly. Public content must pass confidentiality review.

## Governance and delivery
Planning phases P0–P10 and execution gates SDK-G0–G10 are distinct; both require explicit recorded approvals. Each gate records scope, dependencies, owner decisions, evidence, risk, acceptance criteria and status. P0 initial discovery is not complete legal or vendor feasibility verification. Planning draft is not implementation acceptance. No legal/contract terms acceptance, credentials creation, live data calls, repository settings mutation, publication, activation, package release or gate advancement without applicable owner approval.
Use one reviewed documentation change set before implementation; no co-authors or external contributors, operate as verified `kkora` only. Maintain log of any technical implementation coverage separate from formal acceptance. Owner may propose scope changes via governance procedure; retain original IDs, record disposition, trace dependent requirements/tests and update evidence before approval.

## Public/private boundary
SDK = source adapter contracts, file parsers, canonical models, policy controls, safe sync primitives and developer tooling. Consumer = hosted platform, authorization/consent issuance, persistent storage, jobs, audit retention/security operations, UX, analytics, product MCP tools. Consumer integration calls SDK via version pin and contract; not shared repository source copying. Generic MCP framework belongs outside health SDK; no direct dependency on MCP in SDK.

## Planning baseline exit
Owner reviews decision register, provider matrix, risk register, architecture, 95 features, DAG, evidence/test criteria and release/adoption gates. Review by independent authorized reviewer required; no unexplained changes, unresolved critical/high blockers for explicitly approved scope, unverified provider rights or real data in public package. Deferred scope keeps feature IDs and dependencies. Package version promoted to v1.0 only after owner acceptance and any required corrections.
