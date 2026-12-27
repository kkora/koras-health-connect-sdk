# Android Health Connect device test (HC-SDK-004)

**Result: all 19 manual phone tests passed on 2026-12-25 and 2026-12-26, for reading and for change tracking.** After
the last code fixes, the owner repeated seven of them with the updated app, and all seven passed. No phone test is
outstanding. HC-SDK-004 stays BLOCKED_EXTERNAL_PERMISSION, because the approvals below are missing.

All phone tests are read-only and done by hand. Record only pass or fail and the message shown. Never record health
values, exact counts, serial numbers, the phone's source identifier or screenshots.

## Status

| What | State | Decided by |
|---|---|---|
| Implementation | Finished; tested on the JVM and an emulator | tests |
| Phone test | Passed: 19 of 19, then 7 of 7 repeated with the updated app ([limits](#limits-of-this-evidence)) | owner's manual test |
| Source policy | `android_health_connect` is disabled; no approval recorded | owner (SDK-D10) |
| Distribution | Not approved; no Play health-apps declaration | Google and the owner |
| Formal acceptance | NOT_ACCEPTED | owner and an independent reviewer |

## Phone results

The owner did these tests by hand on their own Samsung Galaxy phone with Android API level 37 (Android 14 SDK extension
23) and reported the results.

| # | Test | Phone | Emulator (API 37, synthetic data) |
|---|---|---|---|
| 1 | Without permission nothing is read | passed | passed |
| 2 | Cancelling the consent dialog leaves the phone source off | passed | passed |
| 3 | The phone source asks for a read permission first | passed | passed |
| 4 | Only the selected permissions are granted | passed | passed |
| 5 | Nothing allowed: nothing is read | passed | passed |
| 6 | Steps recorded by the phone are read | passed | not possible: an emulator records none |
| 7 | An unknown app name returns nothing | passed | passed |
| 8 | After access is removed nothing is read | passed | passed |
| 9 | After access is granted again, steps are read again | passed | passed, with no records to return |
| 10 | Reading changes before tracking was started is refused | passed | passed |
| 11 | Change tracking starts | passed | passed |
| 12 | Reading changes at once finds nothing new | passed | passed |
| 13 | New steps recorded by the phone are found | passed | not possible: an emulator records none |
| 14 | Reading again does not repeat them | passed | passed |
| 15 | After the source is changed, tracking must be started again | passed | passed |
| 16 | Tracking an unknown app finds nothing | passed | passed |
| 17 | After a reset, tracking must be started again | passed | passed |
| 18 | After access is removed, tracking stops | passed | passed |
| 19 | After access is granted again, tracking can be restarted | passed | passed |

### Repeated with the updated app

The independent review led to changes in change tracking and background handling. The owner then installed the updated app,
which contains them (merged in PR #6, `b6814a8`), and repeated the affected tests. Reported on 2026-12-26:

| # | Test | Phone |
|---|---|---|
| 10 | Reading changes before tracking was started is refused | passed |
| 11 | Change tracking starts | passed |
| 12 | Reading changes at once finds nothing new | passed |
| 13 | New steps recorded by the phone are found | passed |
| 14 | Reading again does not repeat them | passed |
| 18 | After access is removed, tracking stops | passed |
| 19 | After access is granted again, tracking can be restarted | passed |

The permissions for background reads and older history stayed off.

## Deletions: emulator only

Nothing was deleted on the phone. Two automated tests check deletions against the real Health Connect service:

| Check | Real service on the emulator | Fake client (JVM) |
|---|---|---|
| Deletion of a delivered record is reported | passed | passed |
| A second app adds and deletes its own record: neither is reported, with the filter of the service and with the bridge's own | passed; a third bridge that allows both apps saw the deletion | passed, with Strava, Oura and Garmin app names |
| Another tenant, user or consent grant cannot continue tracking | passed | passed |
| A record deleted and written again under the same ID is kept | passed | passed |
| A record added and deleted between two reads is not reported | passed | — |
| Unusable token ends tracking and asks for a resync | passed, with an invalid token | passed, with an expired token |
| Tracking older than 29 days is not trusted | — | passed |

On the receiver, `HandoffResult.deletes(record)` matches only the same tenant, subject and source (Python unit tests).

## Limits of this evidence

- The phone results are the owner's own report. Nobody else watched the tests, and nothing on the phone was automated.
- The report of the first 19 tests does not name the build. Tests 1 to 9 and 15 to 17 were not repeated with the updated
  app.
- The phone tests do not reach three things: deletions, tracking older than 29 days, and a read refused in the background.
  Deletions are tested on the emulator and the JVM, the other two on the JVM only.
- An aged token was not tested on the real service, because that takes a month.
- This test does not approve live access, storage or any other use of health data.

## How to repeat the phone test

Do not delete or change health records on a personal phone for this test, and do not run the instrumentation tests or
install the test writer there.

1. Build with `python tooling/native_checks.py android`. Then install over the existing app, using the phone's ID from
   `adb devices`:

   ```bash
   adb -s <phone> install -r mobile/android/testapp/build/outputs/apk/debug/testapp-debug.apk
   ```

2. Open **KORAS Bridge Test** and check that `StepsRecord` shows `granted=true`. If not, request it.
3. Work through the table. Messages are added at the bottom of the screen. Do not close the app between steps 11 and 14:
   tracking is kept in memory only. Switching to another app is fine.

| # | Do this | Expected message |
|---|---|---|
| 10 | Tick `StepsRecord` and **Use native phone data source**, and agree. Tap **Read changes** | `tracking not started` |
| 11 | Tap **Start change tracking** | `tracking started, N record(s) from the allowed source` with N of 1 or more |
| 12 | Tap **Read changes** straight away | `0 new or changed, 0 deleted`. A small number is fine if you were moving |
| 13 | Walk for 5 to 10 minutes. Wait until Health Connect shows the new steps, then tap **Read changes** | At least `1 new or changed` |
| 14 | Tap **Read changes** again without walking | `0 new or changed, 0 deleted`, or a small number if you moved |
| 15 | Untick the phone source, enter `com.example.none` as the app, and tap **Read changes** | `source changed, start tracking again` |
| 16 | Tap **Start change tracking**, then **Read changes** | `tracking started, read, 0 records from the allowed source`, then `0 new or changed, 0 deleted` |
| 17 | Tap **Reset change tracking**, then **Read changes** | `Change tracking reset`, then `tracking not started` |
| 18 | Clear the app name, tick the phone source, agree, and start tracking. Remove all access in Health Connect and return to the app, which Android may have closed. Tick both boxes again, agree, and tap **Read changes** | `Phone source: needs a read permission first`, then `tracking not started`, `permission denied, nothing read` or `no source allowed, nothing read` |
| 19 | Request the steps permission again and allow it. Tap **Start change tracking**, then **Read changes** | As in steps 11 and 12 |

## Still needed before HC-SDK-004 can be complete

- An approved `android_health_connect` source policy, recorded with its evidence (SDK-D10, SDK-D19).
- The Play health-apps declaration, for any app that is distributed ([requirements](#google-play-declaration)).
- A review by an independent person, and owner acceptance.

The conformance check refuses to show any provider feature as complete without a recorded approval.

## Google Play declaration

Summary of Google's pages as read on 2026-12-26. Check the current text before you file. The duty falls on whoever
publishes an app that uses the bridge; this repository publishes none.

| Requirement | Source |
|---|---|
| Complete the **Health apps** form in Play Console under App content, also for closed and open testing | [form help](https://support.google.com/googleplay/android-developer/answer/14738291), [publishing guide](https://developer.android.com/health-and-fitness/health-connect/publish) |
| Explain for each data type how it benefits the user. Request only what the app needs, and match the manifest | [guidance](https://support.google.com/googleplay/android-developer/answer/12991134) |
| Have an approved use, such as fitness, coaching, corporate wellness, medical care or research. Advertising, data brokerage and credit decisions are not allowed | [permissions policy](https://support.google.com/googleplay/android-developer/answer/16558241) |
| Publish a privacy policy at a public URL, linked in Play Console and in the app. The permission-rationale screen must show the same policy | [user data policy](https://support.google.com/googleplay/android-developer/answer/10144311), [setup guide](https://developer.android.com/health-and-fitness/health-connect/get-started) |
| Complete the Data safety section. If use may be unexpected, disclose it in the app and get consent first | publishing guide and user data policy |
| Declare the history and background permissions separately, only if used. The bridge requests neither | [data types](https://developer.android.com/health-and-fitness/health-connect/data-types) |
| Plan for an organization account with a D-U-N-S number. Google names medical and research apps; whether a fitness app counts is not clear | [account requirements](https://support.google.com/googleplay/android-developer/answer/10788890) |
| File again when the data types change | publishing guide |

Google states no review time on these pages.
