# Adopting the SDK in a consuming product

This is the integration contract for KORAS Health Connect (or any authorized consumer). It complements
[SDK-ADP-001](../adoption/adoption-and-mcp.md).

```text
Health-data providers and authorized files
                 ↓
KORAS Health Connect SDK  (this package: contracts, import, policy, sync primitives)
                 ↓
Consuming product         (identity, consent issuance, storage, jobs, audit retention, UX)
                 ↓
Product-specific MCP server (in the product, not in the SDK)
                 ↓
AI clients
```

## Steps
1. **Pin a version** of `koras-health-connect-sdk` (local wheel until a release is authorized). Never copy SDK source.
2. **Provide components** to `HealthConnect(SDKConfig(mode="production", ...), ...)`:
   - `GrantVerifier` matching how your product signs consent grants;
   - a durable `ConsentStore` implementing `grants_for`, `get`, `put`, `revoke`;
   - an append-only `AuditSink`; an encrypted `SecretVault` when storing credentials;
   - a `RecordSink` that stages and durably commits a batch before returning a matching `DurableAck`;
   - a `CheckpointStore` with an atomic `compare_and_set`.
3. **Build a `RequestContext` per call** from your authenticated session. Never reuse contexts across users.
4. **Start file-first** with `SyncEngine.import_files` and synthetic data; prove replay, failure and revocation paths.
5. **Route every AI egress through `sdk.ai.evaluate`.** The MCP server calls a product service that calls the SDK and
   only returns `decision.payload`. Never pass raw records, provider tokens, record IDs or routes to a model.
6. **Handle deletion and revocation**: complete `DeletionCoordinator` receipts with real evidence; act on
   `RevocationCoordinator` cleanup tasks (delete stored data, credentials and checkpoints for the revoked source).
7. **Keep live providers disabled** until the SDK owner records a provider approval and your own product gates pass.

A runnable synthetic consumer example, including allowed and denied AI decisions, is in
`samples/reference_api/` and `samples/consumer_ai_disclosure/`.
