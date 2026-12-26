# iPhone HealthKit device test (HC-SDK-003)

**Result: not finished. Setup, consent and the empty source list passed on an iPhone. Reading real records from a selected
source and change tracking have not been tested on a phone yet.** HC-SDK-003 stays BLOCKED_ENVIRONMENT until they pass.

All phone tests are read-only and done by hand. Record only pass or fail and the kind of message shown. Never record health
values, exact counts, device names, identifiers, signing details or screenshots.

## Status

| What | State | Decided by |
|---|---|---|
| Implementation | Finished; unit tests and a simulator test with two writing apps pass | tests |
| Phone test | Open: tests 7 to 20 below | owner's manual test |
| Source policy | `apple_healthkit` is disabled; no approval recorded | owner (SDK-D10) |
| Distribution | Not approved; no App Review | Apple and the owner |
| Formal acceptance | NOT_ACCEPTED | owner and an independent reviewer |

## Phone results so far

The owner did these tests on their own iPhone with an earlier version of the test app and reported them on 2026-12-26.

| # | Test | iPhone |
|---|---|---|
| 1 | Development signing and provisioning | passed |
| 2 | The app installs and starts | passed |
| 3 | HealthKit capability and Apple's permission sheet | passed |
| 4 | Reading can be allowed for selected types only | passed |
| 5 | With an empty allowlist every record is refused | passed |
| 6 | A synthetic envelope is signed | passed |

The iPhone does hold step records of its own. No version of the app has read them yet.

## How to do the phone test

Do not add, change or delete health records on a personal phone for this test. Apps on the phone cannot do it either: the
code that writes synthetic samples is compiled for the simulator only.

1. Open `mobile/ios/TestApp/KorasBridgeTestApp.xcodeproj` in Xcode. Keep your own team and bundle identifier; do not commit
   them.
2. Select the `KorasBridgeTestApp` scheme and your iPhone, then choose **Product > Run**. It installs over the old version.
3. Work through the table. Results appear at the bottom of the screen, newest first. Leave the app open from test 11 to test
   15: change tracking is kept in memory only. Switching to another app for a short time is usually fine.

`N` is any number of 1 or more. `StepCount` may be followed by `, older history not shared` if you share only recent data and
the limit falls inside the last 7 days.

| # | Do this | Expected message |
|---|---|---|
| 7 | Switch on **StepCount** only. Tap **Read selected types** | `StepCount: not read, no source agreed to` |
| 8 | Tap **Request read access** and allow steps if iOS asks. Tap **Discover and select sources** | `Found N source(s), N of them Apple devices`. Your iPhone is in the list as **Apple device** |
| 9 | Switch on only your iPhone, tap **Agree to selected sources**, then **Cancel**. Tap **Read selected types** | `not read, no source agreed to` |
| 10 | Tap **Agree to selected sources** and **Agree**. Tap **Read selected types** | `StepCount: N record(s) from 1 source(s), 0 refused`. **This is the first positive read** |
| 11 | Tap **Read changes** | `Change tracking is not started` |
| 12 | Tap **Start change tracking**, then **Read changes** | `Tracking 1 type(s)`, then `StepCount changes: N record(s) from 1 source(s), 0 refused, 0 deleted` |
| 13 | Tap **Read changes** again straight away | `0 record(s) from 0 source(s), 0 refused, 0 deleted`, or a small number if you moved |
| 14 | Walk for 5 to 10 minutes with the iPhone. Open the Health app until it shows the new steps, return and tap **Read changes** | `N record(s) from 1 source(s)` |
| 15 | Lock the iPhone for a minute, unlock it and tap **Read changes** | A normal result, not an error |
| 16 | If you have an Apple Watch: switch it on as well. Tap **Read changes** | `not read, no source agreed to` |
| 17 | Agree to both and tap **Read changes**. Then start tracking and tap **Read changes** | `the sources changed; start tracking again`, then `N record(s) from 2 source(s)` |
| 18 | In **Settings > Privacy & Security > Health > Bridge Test**, turn steps off. Return and tap **Read changes** and **Read selected types**. iOS may have closed the app; then repeat tests 8 and 10 to 12 first | `0 record(s)` or `not read, the agreed sources are not listed for this type`, for both. The app must not say that access was denied |
| 19 | Turn steps on again, return and tap **Read changes** | Steps recorded in the meantime arrive, or `0 record(s)` if there were none. If the app was closed, start again |
| 20 | Tap **Reset change tracking**, then **Read changes** | `Change tracking reset`, then `Change tracking is not started` |

Two devices with the same name are listed separately and numbered. If you are not sure which one is your iPhone, select one and
compare how recent its steps are in the Health app.

Report for each number: passed, failed or skipped, and the error text of a failure. Please report counts only as "0" or "1 or
more".

## Tested without a phone

| Check | HealthKit in the iOS 27.3 simulator | Fake store (unit tests) |
|---|---|---|
| Nothing is queried without an agreed source, or for a source HealthKit does not list | passed (messages) | passed |
| Only the selected one of two apps with the same name is read | passed | passed |
| The other app's additions and deletions are not reported | passed; with both apps selected its deletions did arrive | passed |
| Deletions of delivered records are reported once, also after the source has no samples left | passed | passed |
| Changing the sources ends tracking until a new start | passed | passed |
| A stored source choice works after loading | passed | — |
| Limited history sharing is noticed | passed | passed; widening it asks for a resync |
| Strava, Oura and look-alike names are never offered or read | — | passed |
| Two Apple devices stay apart, and no identifier is shown or sent | — | passed |
| Another tenant, user or consent grant cannot continue tracking | — | passed |
| Position is kept while reading is switched off | — | passed |
| Locked device, timeout, cancellation, unusable or old anchor | — | passed |

HealthKit in the simulator showed that it reports deletions of **every** app and of any date, even when a query names one
source and a time window. It returns them without a source. Apple does not document this. The bridge therefore reports a
deletion only if it delivered that record before.

## Limits of this evidence

- Apple device sources (`com.apple.health.<UUID>`) do not exist in a simulator. Only the phone test can prove that they are
  found and read.
- What HealthKit answers while reading is switched off is known from Apple's documentation, not from a test.
- Deletions and tracking older than 30 days are not part of the phone test.
- This test does not approve live access, storage, distribution or any other use of health data.

## Still needed before HC-SDK-003 can be complete

- Tests 7 to 20 on an iPhone (16 and 17 only with an Apple Watch).
- An approved `apple_healthkit` source policy, recorded with its evidence (SDK-D10, SDK-D19).
- The HealthKit entitlement for a distributed app, and App Review.
- A review by an independent person, and owner acceptance.
