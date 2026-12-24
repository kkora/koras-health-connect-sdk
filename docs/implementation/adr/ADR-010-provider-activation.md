# ADR-010 — Provider catalog and activation model

Status: Accepted (local engineering).

All eleven named providers appear in `providers.catalog` with their feature ID, access model and status. Statuses:
`DISABLED` (blocked pending external permission), `POLICY_HOLD` (Strava, Oura — registration and policies are refused
in code), `NATIVE_ONLY` (HealthKit, Health Connect, Samsung — no server adapter). Registration of an adapter for a
catalogued source requires an APPROVED `SourcePolicy` with an approval evidence reference and explicit live opt-in;
held sources are refused regardless of configuration.

A generic, declarative `CloudProviderAdapter` (paging, cursor, rate limits, field mapping) is implemented and tested
with a synthetic cloud provider over a mock transport. Provider-specific endpoint and field mappings are not written
until the provider's agreement, entitlement, field matrix and sandbox are established, because writing them now would
mean inventing response shapes attributed to a live provider.
