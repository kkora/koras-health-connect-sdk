# Android Health Connect device test (HC-SDK-004)

**Result so far: partly passed. HC-SDK-004 stays BLOCKED_ENVIRONMENT.** Permissions, default-deny and signing work on a
physical phone. The bridge has not yet returned a real record on one.

The test is read-only. Record only pass or fail and the message shown. Never record health values, exact counts, serial
numbers, the phone's source identifier or screenshots.

## Record

Device: a physical Samsung Galaxy phone with API level 37 and Android 14 SDK extension 23. The owner ran the tests and
reported the results on 2026-12-26. They used the test app from before the phone source was added.

| Check | Phone | Emulator (API 37, synthetic data) |
|---|---|---|
| Health Connect available | passed | passed |
| Grant some permissions, then all 9 for the 8 types | passed | partial grant passed |
| Synthetic envelope signed and verified | passed, 5 envelopes | covered by JVM tests |
| Nothing allowed: nothing is read | passed | passed |
| All permissions revoked: nothing is read, no crash | passed | passed |
| Phone's own steps exist in Health Connect | seen in the Health Connect app | none exist on an emulator |
| Phone source found with `getCurrentDeviceDataSource()` | **not yet run** | passed |
| At least one step record read from the phone source | **not yet run** | not possible; fake client only |
| Records from other apps stay out when only the phone is chosen | **not yet run** | passed |
| Read again after access is revoked and granted again | **not yet run** | passed, with no records to return |

## Retest on the phone

Do not run the instrumentation test on the phone. It writes synthetic records.

1. Build with `python tooling/native_checks.py android`. Then install over the existing app, using the phone's ID from
   `adb devices`:

   ```bash
   adb -s <phone> install -r mobile/android/testapp/build/outputs/apk/debug/testapp-debug.apk
   ```

2. In Health Connect, check that the phone has recorded steps in the last 7 days. If not, walk for a few minutes and
   wait until they appear.
3. Open **KORAS Bridge Test** and work through the table. Messages are added at the bottom of the screen.

| # | Do this | Expected message |
|---|---|---|
| 1 | Remove all access for the app in Health Connect and open the app again. Tick `StepsRecord` and tap **Read selected types** | `StepsRecord: permission denied, nothing read` |
| 2 | Tick **Use native phone data source**, then tap **Cancel** | The box is not ticked |
| 3 | Tick it again and tap **Agree**. Tap **Read selected types** | `Phone source: needs a read permission first`, then `permission denied, nothing read` |
| 4 | Also tick `HeartRateRecord`. Tap **Request selected permissions** and allow both | `granted=true` for both |
| 5 | Untick the phone source, leave the app name empty, and read | `no source allowed, nothing read` for both |
| 6 | Tick the phone source, agree, and read | `Phone source: available for …` including `StepsRecord`, then `StepsRecord: N record(s) from the allowed source` with N of 1 or more. Heart rate: `not provided by this phone`, unless the phone source lists it |
| 7 | Untick the phone source, enter `com.example.none` as the app, and read | `read, 0 records from the allowed source` for both |
| 8 | Remove all access in Health Connect and return to the app. Android may have closed it, which is normal. Tick `StepsRecord` and the phone source, agree, and read | `Phone source: needs a read permission first`, then `permission denied, nothing read` |
| 9 | Request the steps permission again, allow it, and read | `StepsRecord: N record(s) from the allowed source` with N of 1 or more |

Isolation needs one more check if another app also writes steps, such as Samsung Health. In step 6, compare N with the
number of entries Health Connect shows for the phone alone. Report only whether they match.

If step 6 shows `not supported on this phone`, `lookup failed` or 0 records, stop and report that message.

## Still needed before HC-SDK-004 can be complete

- Steps 1 to 9 passed on a physical phone.
- Changes and deletions read on a physical phone. The test app has no button for this yet.
- The Play health-apps declaration, an approved `android_health_connect` policy and owner acceptance.
