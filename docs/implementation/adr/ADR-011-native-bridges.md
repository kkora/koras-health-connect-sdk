# ADR-011 — Native bridge contracts

Status: Accepted (local engineering); native builds BLOCKED_ENVIRONMENT.

Native bridges hand data to the Python SDK as a versioned `NativeHandoffEnvelope` (JSON Schema `schemas/v1/native-handoff.schema.json`).
The Swift package (`mobile/ios`) and Kotlin library (`mobile/android`) define the bridge protocols, authorization
checks and envelope encoding. The Python receiver (`koras_health_connect.mobile`) validates envelopes, platform
permission declarations and consent binding, and is fully tested. Swift/Kotlin sources are not compiled or device-tested
here because no Swift, Kotlin or Gradle toolchain is available. No Samsung or Apple binaries are included.
