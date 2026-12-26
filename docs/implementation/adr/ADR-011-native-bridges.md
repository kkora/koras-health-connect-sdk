# ADR-011 — Native bridge contracts

Status: Accepted (local engineering); platform approval outstanding for all bridges; physical-device testing unfinished for HealthKit and open for Samsung.
Updated 2026-12-25: the bridges now compile and are tested; [ADR-015](ADR-015-record-origin-policy.md) adds the origin policy.

Native bridges hand data to the Python SDK as a versioned `NativeHandoffEnvelope` (JSON Schema `schemas/v1/native-handoff.schema.json`).
The Swift package (`mobile/ios`) and Kotlin library (`mobile/android`) define the bridge protocols, authorization
checks and envelope encoding. The Python receiver (`koras_health_connect.mobile`) validates envelopes, platform
permission declarations and consent binding, and is fully tested. The Swift and Kotlin code is compiled and tested in a
simulator, an emulator and the JVM (`python tooling/native_checks.py`). Only the Health Connect
bridge has passed its phone test, by hand ([record](../android-device-test.md)). The [iPhone test](../iphone-device-test.md) has
begun; no real record has been read yet. The receiver is also
tested against envelopes those native tests produced. The Samsung code is a vendor-neutral interface and has never run
against Samsung's SDK. No Samsung or Apple binaries are included.
