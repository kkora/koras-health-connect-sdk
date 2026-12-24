# SDK-IMP-LIM — Known limitations register

| ID | Limitation | Affected features | Consequence |
|---|---|---|---|
| L-01 | No provider agreement, entitlement, sandbox or credentials exist | 001, 005, 006, 008, 009, 011 | Provider-specific adapters not written; BLOCKED_EXTERNAL_PERMISSION |
| L-02 | Strava and Oura policy holds | 002, 007 | Denial behaviour only; POLICY_HOLD |
| L-03 | No Swift/Kotlin/Gradle toolchain or devices | 003, 004, 010 | Native code not compiled or device-tested; BLOCKED_ENVIRONMENT |
| L-04 | FIT redistribution rights unresolved (FIT Protocol License Agreement; SDK-D11) | 012 | FIT decoding excluded from the public distribution; files are refused with `fit_licence_pending`; the implementation is kept on the local branch `local/fit-implementation` ([review](fit-licensing.md)) |
| L-05 | Hosted CI never executed | all | Workflow files validated locally only |
| L-06 | Encryption/deletion/audit storage are consumer responsibilities | 072, 077, 078, 080 | SDK proves interface behaviour with test doubles only; no infrastructure compliance claim |
| L-07 | Parse-time limit is checked cooperatively between records | 012–015 | A single pathological record cannot be pre-empted mid-decode (bounded by byte limit) |
| L-08 | PyPI name availability/ownership not checked | release | No registry claim |
| L-09 | Incremental sync relies on record start times plus a lookback window (default 3 days) | 052 | A record that reaches the provider later than the lookback window is only picked up by a backfill or full run; providers with modification/sync tokens should page through those instead |
| L-10 | Default replay guards (webhooks, native handoff) and the dedup index are in-memory | 053, 057, 003, 004, 010 | Multi-process or restarting deployments must supply durable shared implementations |
| L-11 | A consumer consent store may re-insert a revoked grant version | 022, 079 | The SDK honours the latest signed version only; un-revocation protection is the store's responsibility (W1 review LOW #8) |
| L-12 | CI actions are pinned to major-version tags, not commit SHAs; the workflow was checked with actionlint 1.7.12 without shellcheck | release | Pin to reviewed SHAs and run once on hosted runners before relying on CI (see L-05) |
| L-13 | macOS and Linux test runs exist only as CI matrix entries | all | Locally verified on Windows 11 with Python 3.12.10 and 3.13.7 only |
| L-14 | The native handoff replay guard records an `envelope_id` before the policy and consent check | 003, 004, 010 | Fails closed: an envelope denied by a transient policy or consent-store error cannot be retried as-is; the bridge must sign a new envelope with a fresh `envelope_id` |
| L-15 | TCX and Garmin TrackPointExtension element names come from publicly hosted Garmin XML schemas that carry no licence agreement | 014 | Only published element names are matched and no schema file ships; recorded for owner review |
