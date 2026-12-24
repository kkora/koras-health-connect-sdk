# Configuration and initialization (HC-SDK-084)

`SDKConfig` is immutable and validated. Defaults are safe:

| Field | Default | Notes |
|---|---|---|
| `mode` | `offline` | `synthetic` (tests/demos), `offline` (synthetic + files), `production` (test-only sources refused) |
| `allow_network` | `False` | Only permitted in `production` mode |
| `enabled_live_providers` | empty | Requires `allow_network`; held sources (Strava, Oura) can never be listed |
| `file_limits` | 64 MiB, 1M records, 2M XML elements, JSON depth 64, 30 s | See `FileLimits` |
| `retry` | 5 attempts, 0.5 s base, 30 s cap, Retry-After ≤ 300 s | See `RetrySettings` |
| `telemetry_enabled` | `False` | Telemetry is allowlisted and identifier-free |
| `audit_required` | `True` | A failing required audit sink blocks the operation (HC-POL-005) |
| `decision_ttl_seconds` | 300 | Upper bound on policy decision lifetime |

`SDKConfig.load(**values)` raises `ConfigurationError` (HC-CFG-001) naming only the invalid fields.

`HealthConnect(config, grant_verifier=..., consent_store=..., audit_sink=..., telemetry_sink=..., vault=..., clock=...)`
composes the SDK from injected components. A grant verifier is mandatory. Production mode additionally requires a
consumer consent store and audit sink (not the in-memory reference classes) and an encrypted vault if one is supplied.
Construction opens no network connections and starts no threads.
