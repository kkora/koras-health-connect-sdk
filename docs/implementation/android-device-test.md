# Android Health Connect device test (HC-SDK-004)

**Result so far: reading works on a physical phone. Change tracking has not been tried there yet, so HC-SDK-004 stays
BLOCKED_ENVIRONMENT.**

All phone tests are read-only and done by hand. Record only pass or fail and the message shown. Never record health
values, exact counts, serial numbers, the phone's source identifier or screenshots.

## Status

| What | State | Decided by |
|---|---|---|
| Implementation | Finished; tested on the JVM and an emulator | tests |
| Phone test: reading | Passed on 2026-12-26 | owner's manual test |
| Phone test: change tracking | **Not yet run** ([steps](#change-tracking-test-on-the-phone)) | owner's manual test |
| Distribution | Not approved: no Play health-apps declaration, no approved `android_health_connect` policy | Google and the owner |
| Formal acceptance | NOT_ACCEPTED | owner and an independent reviewer |

## Reading: passed on the phone

Device: Samsung Galaxy S24+, API level 37, Android 14 SDK extension 23. The owner did all nine tests by hand on
2026-12-26 and reported the results from screenshots, which are not kept here. Nothing on the phone was automated.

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

The owner also confirmed that the number of step records matched the phone's own entries in Health Connect, that heart
rate was reported as not provided by the phone, that synthetic envelopes were signed and verified, and that the app did
not crash.

## Change tracking: emulator results

| Check | Real service on the emulator | Fake client (JVM) |
|---|---|---|
| New records are reported once | passed | passed |
| Deletion of a delivered record is reported | passed | passed |
| Other apps' records and deletions are never reported | passed | passed |
| First record of an app that never wrote before is found | passed | — |
| A record deleted and written again under the same ID is kept | passed | passed |
| Unusable token ends tracking and asks for a resync | passed, with an invalid token | passed, with an expired token |
| Access removed: tracking ends; granted again: it must be started again | passed | passed |
| Another user, consent grant or source selection cannot continue it | source change passed | passed |

An aged token was not tested on the real service, because tokens last about 30 days. Android's client library reports
invalid and expired tokens in the same way.

**Deletions are tested on the emulator only.** Do not delete or change health records on a personal phone for this test,
and do not run the instrumentation test there: it writes synthetic records.

## Change-tracking test on the phone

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

- If step 13 still shows 0 after Health Connect shows the new steps, stop and report that. Android does not document
  whether the phone's own steps appear in its change log.
- If any step shows deleted records although you deleted nothing, report the step but not the number. The phone may
  replace its own entries.

## Still needed before HC-SDK-004 can be complete

- Steps 10 to 19 passed on a physical phone.
- The Play health-apps declaration and an approved `android_health_connect` policy.
- Independent review and owner acceptance.
