# ADR-005 — Fail-closed policy engine and sealed adapter reads

Status: Accepted (local engineering).

A single `PolicyEngine` intersects trusted context, source policy, consent grant, operation, data category, field
classification and destination. Any missing input, unknown source/category/purpose, expired or revoked grant, stale
policy or internal error yields DENY with a typed reason. Consent never widens a source policy; consumer configuration
can only narrow SDK-shipped policies.

An ALLOW decision for a read produces an `AuthorizedReadRequest` sealed with an HMAC over the decision fields using a
per-engine random key. `BaseProviderAdapter.read_page` verifies the seal, its expiry and its scope before calling the
adapter's implementation, so a caller cannot obtain provider data by calling the adapter with a hand-made request.
This is an in-process integrity control, not a defence against code that can read process memory.
