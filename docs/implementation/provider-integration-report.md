# Provider integration report

Covers branch `feat/provider-integrations-native-validation`, started from `develop` at
`3dc3c11e4f7099961613a00361c6255e76af66c1`. Facts about accounts and applications were reported by the owner on
2026-12-25.

**In short:** the three native bridges now build and work with synthetic data in a simulator and an emulator. No provider
status changed: 83 features are COMPLETE_LOCAL and 12 are outstanding, as before. Nothing was published, activated or
accepted, and no personal health data was read.

**Update 2026-12-26:** all 19 manual phone tests of the Health Connect bridge passed, for reading and for changes
([record](android-device-test.md)). After the last fixes the owner repeated seven of them with the updated app, and all
passed. HC-SDK-004 moved from BLOCKED_ENVIRONMENT to BLOCKED_EXTERNAL_PERMISSION: it still has no
approved source policy and no Play declaration.

The HealthKit bridge passed 18 of 20 manual tests on an iPhone, including real reads and changes; two were skipped because no
Apple Watch was available ([record](iphone-device-test.md)). HC-SDK-003 made the same move: it still has no approved source
policy, no distribution entitlement and no App Review. The totals are now 83 complete, 9 blocked by permission, 1 blocked by
a missing device test (Samsung) and 2 on policy hold.

## What changed

- **Native bridges.** The Swift and Kotlin code had never been compiled. It now builds, reads through the real HealthKit
  and Health Connect APIs, and produces envelopes the Python receiver accepts. See the [native guide](../../mobile/README.md).
- **Two defects fixed.** The Swift bridge wrote timestamps the receiver could not read, and the Kotlin bridge left out
  required fields. Neither bridge would have worked.
- **One policy gap closed.** Envelopes did not say which app wrote a record, so Strava or Oura data could have come in
  through a phone. Records now need an allowlisted origin
  ([ADR-015](adr/ADR-015-record-origin-policy.md)).
- **Provider terms reviewed.** No cloud provider passes the rights gate for a public SDK, so no provider adapter was
  written ([gate review](provider-compliance-matrix.md#permission-gate-review-2026-12-25)).
- **Strava and Oura reviewed.** Recommendation: keep both holds ([policy review](strava-oura-policy-decision.md)).
- **Postman callback corrected.** The WHOOP and Polar templates now use the callback the owner registered.

## Native test evidence

Run on macOS (arm64) with `python tooling/native_checks.py`. All data is synthetic.

| Check | Environment | Result | Physical device |
|---|---|---|---|
| Swift package tests | iOS 27.3 simulator, Xcode 27.3, Swift 6.4.4 | 14 passed | not run |
| HealthKit flow: permission sheets, source choice, read, paging, changes, deletion, a second writing app | iOS 27.3 simulator, test app | 1 passed | [18 of 20 manual tests passed, 2 skipped](iphone-device-test.md#phone-results); no deletions there |
| iPhone build of the test app | unsigned | builds | signed and installed by the owner |
| Kotlin tests (includes the Samsung interface with a fake reader) | JVM, JDK 25, Gradle 9.6.0 | 43 passed | not applicable |
| Android lint, library and test apps | Android Gradle Plugin 9.5.3 | clean, warnings are errors | not applicable |
| Health Connect flow: denied, partial grant, read, origin filter, changes, deletion, a second writing app | Android API 37 emulator, real Health Connect service | 2 passed | [19 manual tests passed](android-device-test.md#phone-results), 7 of them again with the updated app; no deletions there |
| Samsung Health Data SDK | — | not run | needs the owner to accept the licence |
| Native envelopes in the Python receiver | Swift, Kotlin and Samsung interface, key generated per run | accepted; tampered payload and wrong key refused | not applicable |

Python test results are in the [test inventory](test-inventory.md). Review findings are in the [review log](review-log.md).

## Outstanding features

| Feature | Blocked scope and reason | Done so far | Evidence needed | Owner's next step |
|---|---|---|---|---|
| 001 Garmin | Adapter. A personal key gives no business or SDK rights | Generic cloud adapter, OAuth and denial tests | Written authorization and the field reference | Apply to the business programme |
| 002 Strava | Everything. Policy hold | Hold enforced for source IDs and phone records | A recorded owner and legal decision | Confirm the full hold or pursue an agreement |
| 003 Apple HealthKit | Live use and release. No approved source policy; no distribution entitlement | Bridge, test app, simulator tests and [phone test](iphone-device-test.md) | Recorded policy approval, HealthKit entitlement, App Review | Decide on the source policy (SDK-D10); finish company enrolment |
| 004 Android Health Connect | Live use and release. No approved source policy; no Play declaration | Bridge, test app, emulator tests and phone test | Recorded policy approval, Play health-apps declaration | Decide on the source policy (SDK-D10) |
| 005 Google Health | Adapter. SDK distribution and AI position not confirmed | Generic adapter; gated Postman templates tested on a mock | Written answer, OAuth verification, CASA | Ask Google about an open-source adapter |
| 006 WHOOP | Adapter. Terms restrict redistribution and components that work like the API | Same | Written answer from WHOOP | Ask WHOOP before making requests |
| 007 Oura | Everything. Policy hold | Hold enforced for source IDs and phone records | A recorded owner and legal decision | Confirm the full hold or pursue an agreement |
| 008 Polar | Adapter. The licence does not address source distribution or an open-source adapter | Generic adapter; gated Postman templates tested on a mock | Written answer from Polar | Ask Polar's business support about source distribution |
| 009 COROS | Everything. Application pending, no public reference | Generic adapter and denial tests | Partner approval, terms and field reference | Wait for the reply |
| 010 Samsung Health | Use of Samsung's SDK. Licence not reviewed; no device test | Vendor-neutral interface tested with a fake | Licence position, device-test record, partner approval | Read the licence, then follow the native guide |
| 011 Suunto | Everything. Application under review, no public reference | Generic adapter and denial tests | Partner acceptance, terms and field reference | Wait for the reply |
| 012 FIT import | Decoding. Redistribution rights unresolved (SDK-D11) | Refusal with `fit_licence_pending`, tested | Written answer from Garmin | Send the question |

The safe next step after each answer is the
[activation checklist](../guide/provider-onboarding/provider-activation-checklist.md). It starts with recording the
rights, before any code.
