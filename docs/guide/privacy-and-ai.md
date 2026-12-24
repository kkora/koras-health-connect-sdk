# Privacy, AI disclosure and data rights (HC-SDK-070..081)

| Control | API | Behaviour |
|---|---|---|
| Classification | `privacy.classification` | Every field classified; unknown → most restrictive |
| Sensitive data | `privacy.sensitive.project` | Routes, identifiers, secrets and extensions excluded by default |
| AI disclosure | `sdk.ai.evaluate(ctx, records)` | Separate deny-by-default decision; identifier-free payloads; audited; retention-aware |
| Export | `sdk.exporter.export(ctx, records, fmt)` | Policy-filtered JSON/NDJSON/CSV, formula-safe, audited |
| Retention | `sdk.retention` | Expired records denied through SDK interfaces; deletion obligations returned |
| Deletion | `DeletionCoordinator` | Complete only with evidenced consumer receipts; idempotent per request |
| Revocation | `sdk.revocation.revoke(...)` | Denies further decisions, cancels in-flight work, opens tracked cleanup |
| Audit | `sdk.audit` | Pseudonymous scope references; required sink failure blocks the operation |
| Encryption | `privacy.encryption` | Interfaces plus an optional AES-256-GCM reference vault; no infrastructure compliance claim |

The SDK has no MCP or AI dependency. A downstream MCP server must call `sdk.ai.evaluate` (or its own equivalent policy
service built on it) before placing any health data into a model context.
