# Consent and policy (HC-SDK-022, 074, 082)

Every operation takes an explicit `RequestContext` (tenant, subject, source, optional connection, purpose, destination).

- **Consent grants** are issued and signed by the consuming product. The SDK verifies them with an injected
  `GrantVerifier` (for example `HmacGrantVerifier`). Only the newest version of a grant counts; revocation on any version
  revokes it.
- **Source policies** encode what each source permits (categories, purposes, destinations, export, location, AI
  disclosure, retention, redistribution). SDK baselines are restrictive; consumer configuration can only narrow them
  (`PolicyRegistry.restrict`). Activating a disabled source requires an approval evidence reference.
- **The policy engine** (`sdk.engine.decide`) requires both. Any missing input, unknown value or internal error denies.
  ALLOW decisions are sealed, scoped to the context, short-lived and re-checkable (`recheck`) for revocation.

An allowed AI disclosure covers passing the listed fields to an assistant for that request. It is never permission to
train, embed or index ([ADR-015](../implementation/adr/ADR-015-record-origin-policy.md)).

Policy-hold sources (`strava`, `oura`, and any ID in their family) cannot be registered, enabled or widened.
