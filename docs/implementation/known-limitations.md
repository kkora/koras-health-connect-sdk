# SDK-IMP-LIM — Known limitations register

| ID | Limitation | Affected features | Consequence |
|---|---|---|---|
| L-01 | No provider agreement, entitlement, sandbox or credentials exist | 001, 005, 006, 008, 009, 011 | Provider-specific adapters not written; BLOCKED_EXTERNAL_PERMISSION |
| L-02 | Strava and Oura policy holds | 002, 007 | Denial behaviour only; POLICY_HOLD |
| L-03 | No Swift/Kotlin/Gradle toolchain or devices | 003, 004, 010 | Native code not compiled or device-tested; BLOCKED_ENVIRONMENT |
| L-04 | FIT redistribution rights unresolved (FIT Protocol License Agreement; SDK-D11). Owner decided on 2026-12-24 to request written clarification from Garmin | 012 | FIT decoding excluded from the public distribution; files are refused with `fit_licence_pending`; the implementation is kept on the local branch `local/fit-implementation` ([review](fit-licensing.md)) |
| L-05 | Hosted CI has run on PR #1 only (all jobs green on 2026-12-24) | all | Re-run on every change; a green run is not release approval |
| L-06 | Encryption/deletion/audit storage are consumer responsibilities | 072, 077, 078, 080 | SDK proves interface behaviour with test doubles only; no infrastructure compliance claim |
| L-07 | Parse-time limit is checked cooperatively between records | 012–015 | A single pathological record cannot be pre-empted mid-decode (bounded by byte limit) |
| L-08 | PyPI name not registered (checked read-only 2026-12-24T22:31Z: `koras-health-connect-sdk`, `koras-health-connect`, `koras_health_connect` and `koras-hc-sdk` return 404 from the JSON and simple APIs) | release | Name is currently unused; PyPI may still refuse confusable names at upload time; nothing was registered or reserved |
| L-09 | Incremental sync relies on record start times plus a lookback window (default 3 days) | 052 | A record that reaches the provider later than the lookback window is only picked up by a backfill or full run; providers with modification/sync tokens should page through those instead |
| L-10 | Default replay guards (webhooks, native handoff) and the dedup index are in-memory | 053, 057, 003, 004, 010 | Multi-process or restarting deployments must supply durable shared implementations |
| L-11 | A consumer consent store may re-insert a revoked grant version | 022, 079 | The SDK honours the latest signed version only; un-revocation protection is the store's responsibility (W1 review LOW #8) |
| L-12 | CI actions are pinned to full commit SHAs verified against their release tags (checkout v7.0.1, setup-python v7.1.0, setup-node v7.2.0, upload-artifact v7.0.2); shellcheck was not available locally | release | Re-verify pins when updating; a test enforces SHA pinning |
| L-13 | Linux and macOS are verified only through hosted CI (PR #1: all six test jobs green) | all | Local verification is on Windows 11 with Python 3.12.10 and 3.13.7 |
| L-14 | The native handoff replay guard records an `envelope_id` before the policy and consent check | 003, 004, 010 | Fails closed: an envelope denied by a transient policy or consent-store error cannot be retried as-is; the bridge must sign a new envelope with a fresh `envelope_id` |
| L-15 | TCX and Garmin TrackPointExtension element names come from publicly hosted Garmin XML schemas that carry no licence agreement | 014 | Only published element names are matched and no schema file ships; recorded for owner review |
| L-16 | The privacy policy and data governance documents are drafts pending owner verification and legal review; owner information (contact, address, retention periods) is missing and the policy is not published | 089, 001–011 | The policy must not be cited as in effect or used in provider forms until published; it is not a compliance certification ([checklist](../legal/privacy-compliance-checklist.md)) |
