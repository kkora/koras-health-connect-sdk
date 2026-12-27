# iPhone HealthKit device test (HC-SDK-003)

**Result: 18 of 20 manual phone tests passed on 2026-12-26; tests 16 and 17 were skipped because no Apple Watch was
available.** The app read the iPhone's own records from a selected source and followed new ones. The missing phone test no
longer blocks HC-SDK-003. Its status is now BLOCKED_EXTERNAL_PERMISSION, because the approvals below are missing.

All phone tests are read-only and done by hand. Record only pass or fail and the kind of message shown. Never record health
values, exact counts, device names, identifiers, signing details or screenshots.

## Status

| What | State | Decided by |
|---|---|---|
| Implementation | Finished; unit tests and a simulator test with two writing apps pass | tests |
| Phone test | Passed: 18 of 20; 2 skipped, no Apple Watch ([limits](#limits-of-this-evidence)) | owner's manual test |
| Source policy | `apple_healthkit` is disabled; no approval recorded | owner (SDK-D10) |
| Distribution | Not approved; no App Review | Apple and the owner |
| Formal acceptance | NOT_ACCEPTED | owner and an independent reviewer |

## Phone results

The owner did these tests by hand on their own iPhone and reported them on 2026-12-26. The numbers match the
[test steps](#how-to-do-the-phone-test).

| # | Test | iPhone |
|---|---|---|
| 1 | Development signing and provisioning | passed |
| 2 | The app installs and starts | passed |
| 3 | HealthKit capability and Apple's permission sheet | passed |
| 4 | Reading can be allowed for selected types only | passed |
| 5 | With an empty allowlist every record is refused | passed |
| 6 | A synthetic envelope is signed | passed |
| 7 | Nothing is read before a source is agreed to | passed |
| 8 | The iPhone is found and listed as an Apple device | passed |
| 9 | Cancelling the consent question leaves reading off | passed |
| 10 | The iPhone's own records are read from the one selected source | passed |
| 11 | Reading changes before tracking was started is refused | passed |
| 12 | Change tracking starts and delivers the existing records | passed |
| 13 | Reading again at once does not repeat them | passed |
| 14 | New steps recorded by the iPhone are found | passed, after tracking was started again (see below) |
| 15 | Reading changes works after the iPhone was locked and unlocked | passed |
| 16 | A newly selected Apple Watch is not read before it is agreed to | skipped, no Apple Watch |
| 17 | Adding the Watch ends tracking; a new start reads both devices | skipped, no Apple Watch |
| 18 | With reading switched off nothing is read, and the app does not claim a denial | passed |
| 19 | After reading is switched on again, changes can be read | passed |
| 20 | Tracking can be reset, and reading changes is then refused | passed |

**Test 14.** The app had restarted, so its change tracking was gone: the test app keeps it in memory only. The owner set up
the session again and started tracking anew. New steps then arrived as changes. This is how the test app is meant to work. A
real app must store the tracking state itself.

The owner saw no unexpected deletions. Nothing was deleted on the iPhone, so this does not show that a real deletion is
reported.

## How to do the phone test

These are the steps for tests 7 to 20. Use them again after a change to the bridge or the test app.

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
| 10 | Tap **Agree to selected sources** and **Agree**. Tap **Read selected types** | `StepCount: N record(s) from 1 source(s), 0 refused` |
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

- The phone results are the owner's own report. Nobody else watched the tests, and nothing on the phone was automated.
- One iPhone was tested. The report does not name the build. Tests 7 to 20 need the source selector, which was added in
  PR #7 (`e911c3a`). Tests 1 to 6 were first done with an earlier version of the app.
- Two Apple devices side by side were not tested on real devices (tests 16 and 17). Keeping them apart is shown only by unit
  tests, because a simulator has no Apple device sources (`com.apple.health.<UUID>`).
- The phone tests do not reach deletions or tracking older than 30 days. Deletions are tested in the simulator and in unit
  tests, old tracking in unit tests only.
- One rare case can still miss samples written while reading was switched off
  ([ADR-015](adr/ADR-015-record-origin-policy.md)). The phone test does not cover it.
- This test does not approve live access, storage, distribution or any other use of health data.

## Still needed before HC-SDK-003 can be complete

- An approved `apple_healthkit` source policy, recorded with its evidence (SDK-D10, SDK-D19).
- The HealthKit entitlement for a distributed app, and App Review.
- A review by an independent person, and owner acceptance.
- Tests 16 and 17 with an Apple Watch, before anyone relies on reading from two devices.
