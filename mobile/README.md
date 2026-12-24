# Native bridge contracts (HC-SDK-003, HC-SDK-004, HC-SDK-010)

**Status: BLOCKED_ENVIRONMENT and BLOCKED_EXTERNAL_PERMISSION.** These sources define the bridge contract.
They have **not been compiled or run**: no Swift, Kotlin or Gradle toolchain and no test devices were available, and
no platform entitlement (HealthKit), Play health-apps declaration (Health Connect) or Samsung partnership exists.

| Path | Contents |
|---|---|
| `ios/` | Swift package `KorasHealthConnectBridge`: HealthKit authorization checks, paged reads, envelope signing |
| `android/` | Kotlin library: Health Connect availability/permission checks, change-token handling, envelope signing |
| `android/.../samsung/` | Samsung Health interface only. **The Samsung Health Data SDK is not bundled**; redistribution rights are unverified |

All bridges emit a `NativeHandoffEnvelope` (`schemas/v1/native-handoff.schema.json`) signed with HMAC-SHA256 using a
key provisioned by the consuming app's backend. The Python receiver (`koras_health_connect.mobile`) validates it and is
fully tested. Bridges never upload data on their own and never assume background or history permissions.

Each envelope carries a unique `envelope_id` and a timezone-aware `created_at`. The receiver rejects replays and
envelopes older than 10 minutes or more than 2 minutes in the future (both configurable). It uses an in-memory replay
guard by default; deployments with several processes must supply a shared, durable `HandoffReplayGuard`. Deletion
notices, resync flags and page tokens are returned only after the same policy and consent check as records.
