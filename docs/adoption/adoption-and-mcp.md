# SDK-ADP-001 — Consumer adoption and MCP boundary

SDK remains independent of the Health Connect product, generic enterprise Connect SDK, shared infrastructure/control plane and AI protocols. Public interfaces serve other authorized consumers. The private Health Connect product will consume a pinned released SDK version via normal dependency management, not copy or fork implementation. Keep private implementation, tenant identities, internal architecture details, commercial product workflows, credentials and evidence out of public repository. 

## Responsibility matrix
| Responsibility | Public SDK | Consumer product / infrastructure |
|---|---|---|
| Provider/file adapter contracts, models, normalized data | Own | Consume |
| Scope and policy enforcement library | Own reusable decision contracts/filters | Authenticate, issue/verify consent and enforce across persistence/endpoints |
| Secret storage, database, job scheduling | Inject secure interfaces and sync primitives | Own operational storage, key management, durable transaction/ack, jobs and deletion |
| Metrics | Source-provided data/normalization | Analytics, UX, coaching and business logic |
| MCP protocol | No protocol dependency | Shared generic MCP framework may be adopted from separate approved component |
| MCP tools and AI interactions | Explicit SDK disclosure decision only (HC-SDK-075) | Product-specific authorized tools/resources/prompts, identity/entitlements, downstream AI policy |
| Public SDK release | Independent approved artifact | Pin version; test and separately approve integration |

## MCP contract
MCP server sits in product layer or approved separate framework. It calls a consumer policy-enforced service which calls the SDK. No raw source data, credentials, unauthorized field, cross-user data or location exposed through tool results, resources, prompts, telemetry or error messages. AI output allowed only when source-specific rights and user consent permit that purpose/destination; default deny, no passthrough of provider tokens. Do not aggregate provider MCP data or use it to bypass policy. No MCP feature IDs added to this 95-feature register. Propose separate product `HC-MCP` catalogue in private plan, and generic MCP infrastructure outside SDK; separate owner scope and feature reconciliation before work.

## Adoption checklist
1. Obtain private master register and current accepted scope via authorized private source. Trace each SDK-dependent product requirement to exact SDK feature/version, no status auto-completion. 
2. Validate package compatibility, supported runtime, architecture, source policy and native bridge requirements.
3. Wire consumer identity/consent, secure storage, durable ack/transactions, retention/delete receipts, audit and log redaction. Start with synthetic/offline data. 
4. Prove allowed + denied file-first end-to-end path, replay/failure, isolation, revocation, and explicit AI denial/field policy. No live providers until separately authorized in both SDK and product.
5. Use owner-reviewed dependency pin PR, CI/contract evidence, rollback to previous accepted version; product gate owner approval independent from SDK release. 
6. Product-specific MCP publishing, platform review, analytics, commercial tiers or hosted deployment remain separate gates.
