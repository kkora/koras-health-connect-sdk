# Native bridges (HC-SDK-003, HC-SDK-004, HC-SDK-010)

**Status: blocked, none approved for release.** The Swift and Kotlin bridges compile and pass their tests on a simulator,
an emulator and the JVM. The Health Connect bridge has also passed the owner's
[manual phone test](../docs/implementation/android-device-test.md), for reading and for changes. The
[iPhone test](../docs/implementation/iphone-device-test.md) has begun but **no real record has been read yet**. The Samsung bridge
has **not been tested on a physical device**. No platform approval exists (HealthKit provisioning and App Review, the Play
health-apps declaration, Samsung partnership).

| Path | Contents | Checked so far |
|---|---|---|
| `ios/` | Swift package `KorasHealthConnectBridge`: HealthKit authorization, source selection, paged reads, change tracking, envelope signing | Unit tests and a full flow with two writing apps in the iOS simulator; device build; setup and consent on an iPhone |
| `android/` | Kotlin library: Health Connect availability, permissions, paged reads, change tokens, origin policy, envelope signing | JVM tests, Android lint, two end-to-end tests against the real Health Connect service on an emulator, one of them with a second writing app; manual phone test |
| `android/.../samsung/` | Vendor-neutral rules behind a `SamsungHealthReader` interface | JVM tests with a fake reader. **The Samsung Health Data SDK is not bundled, and nothing here has run against it** |

All tests use synthetic data.

## How a bridge works

1. Your app asks for read permission, for the types it needs.
2. The bridge reads a page and drops records whose writing app is not on your **origin allowlist**. The list starts
   empty, and Strava and Oura can never be added (see [ADR-015](../docs/implementation/adr/ADR-015-record-origin-policy.md)).
3. Your app puts the page in a `NativeHandoffEnvelope`
   ([schema](../schemas/v1/native-handoff.schema.json)) and signs it with HMAC-SHA256.
4. Your app sends the exact signed bytes to your backend, where `NativeHandoffReceiver` checks the signature,
   freshness, replay, permissions, origin, source policy and consent.
5. Once the backend accepts the page, your app stores the anchor or change token on the device.

The bridges are read-only and never upload anything. They do not request background or history access. The library
manifest declares no permissions, so your app must declare the ones it uses.

**Your responsibilities:**

- Issue the handoff key from your backend and keep it in the Keychain or Android Keystore. Never ship it in the app.
- Provide a shared, durable `HandoffReplayGuard` if the backend has several processes or restarts. The default guard
  is in memory only.
- Create a new envelope, with a new `envelope_id`, for every attempt. Envelopes older than 10 minutes are refused.
- Treat `<id>` and `<id>/<index>` as one Health Connect record. A heart-rate series is split into one record per
  sample. When a deletion **or an update** arrives for `<id>`, first delete everything you stored under `<id>` and
  `<id>/…`, whatever its version. Otherwise samples from the old version remain. For an update, do this only when `<id>` or
  `<id>/0` arrives: a long series can continue in the next envelope. This works only if you process the envelopes of a page
  one at a time and in order. If one of them fails, send the whole page again from the first envelope.
- In the envelope, pass `permissions(types)` with only the types the user consented to. If a granted type is not covered
  by the consent, the receiver refuses every envelope that contains a deletion.
- Start a sync in this order: get a change token, read the window, then follow the token. The other way round loses
  changes made in between. Do the same when the bridge reports `resyncRequired`.
  On iOS the first pages of `changes` deliver the window themselves.

## Data types

| Metric | HealthKit | Health Connect | Samsung interface |
|---|---|---|---|
| Heart rate, steps, running | yes | yes | yes |
| Resting heart rate, blood oxygen, VO2 max, active energy | yes | yes | no |
| Heart rate variability | SDNN | RMSSD | no |

SDNN and RMSSD are different measures. The receiver labels the method and they must not be compared directly.

## What the platforms do not tell you

- **HealthKit never reveals a read denial.** No samples can mean empty, denied or revoked. In an iOS envelope,
  `granted` means only that the user answered the request.
- **iOS users can share a limited period**, such as the past 30 days. `HealthKitPage.readableFrom` says so if the window starts
  earlier. Never treat the first record as the start of someone's history.
- **Health Connect serves 30 days before the first grant** unless the history permission is granted. The bridge reports
  `historyMayBeTruncated`.
- **Health Connect refuses reads in the background** unless the background permission is granted. The bridge then fails
  with `BACKGROUND_NOT_ALLOWED`, not `PERMISSION_DENIED`: read again in the foreground and keep the change tracking.
  `scopes()` tells you beforehand whether the history and background permissions are granted or unsupported.
- **A missing distance is reported as unknown**, never as zero. On Android the distance is the sum of the app's distance
  records inside the run. It is unknown if they overlap or cross the start or end of the run. If the app recorded
  distance for only part of the run, the sum covers only that part.
- **A deletion does not say which app wrote the record.** Both bridges report only deletions of records they
  delivered. On the backend, match them with `HandoffResult.deletes(record)`.

## Choosing sources on iOS

```swift
try await setup.requestAuthorization(for: types)              // setup: a bridge with OriginPolicy(sources: [])
let found = try await setup.discoverSources(for: types)       // show found.sources, let the user choose and agree
let bridge = HealthKitBridge(connection: connection, origins: OriginPolicy(sources: agreed))
let page = try await bridge.readPage(type, from: start, to: end)   // repeat with page.nextPageToken
```

- An Apple device appears as `.appleDevice`. HealthKit does not say whether it is an iPhone or a Watch, so show `name` and let
  the user decide. Never decide by name yourself, and do not store, log or send it. Names can repeat: number the entries.
- `encode()` and `HealthSource.decode` keep the choice for the next launch, in app-private storage without backup.
- Records of an Apple device leave with a label such as `com.apple.health.source-0123456789abcdef`. Allow
  `com.apple.health.source` on the receiver. `com.apple.health` admits only values typed into the Health app. The label stays the
  same for one person and device, so treat it as personal data.
- Check `status` when a page is empty. `.read` with no records means "nothing to export", never "denied".
- Keep `connection` and the sources the same while you follow page tokens. If a later page is `.sourceNotFound`, reading was
  probably switched off and the window is incomplete.

## Following changes on iOS

```swift
var tracking = try bridge.startTracking(types, from: start, previous: stored)
// for each type, repeat while result.hasMore:
let result = try await bridge.changes(type, tracking)
save(tracking.remember(type, result.page))      // before sending
deliver(result.page)
tracking = result.tracking; save(tracking)      // only after the backend accepted it
```

- The first pages deliver the window from `start`; later ones deliver what changed. There is no separate read.
- Call `changes` for one type after the other and pass on the newest `tracking`. Two calls that start from the same value lose
  each other's notes.
- After `.selectionChanged`, `.notTracked` or `.trackingEnded`, call `startTracking` again with `previous`. The backend then has to
  catch up as described for Android below. **An empty window after a restart is not proof that records were deleted:** reading may
  be switched off. Do not erase stored data because of it.
- A locked iPhone gives `deviceLocked`. Try again with the same `tracking` once it is unlocked.
- Tracking ends if for 30 days no sample of the selected sources could be seen in the window. Without an `end`, this happens only
  if the window is empty or reading is off.
- Call `stop` when the user no longer shares a type. Delete the stored tracking when the user disconnects.
- HealthKit also hands the app the IDs of samples that other apps deleted. The bridge drops them. Say so in your consent text.

## Reading the Android phone's own records

Health Connect stores steps counted by the phone under an identifier that differs per phone and per app. Look it up each
time, and only after the user has agreed to use the phone as a source:

```kotlin
val phone = (NativePhoneSource.resolve(context) as? NativePhoneResult.Available)?.source
val bridge = HealthConnectBridge.create(context, OriginPolicy(allowedApps, phone))
```

- The lookup needs Android 14 or later with SDK extension 22, and at least one granted read permission. Otherwise it
  returns `Unsupported` or `PermissionRequired`. `Failed` means try again later.
- Do not store or log the identifier. Records leave the phone with the origin `com.android.healthconnect.phone`, so add
  that to `allowed_origins` on the receiver.
- Check `BridgePage.status` when a page is empty. Only `READ` means there really were no records.

## Following changes on Android

```kotlin
var tracking = bridge.startTracking(connection, types, previous = stored)  // 1. get the tokens
// 2. for every page of the window:
tracking = tracking.remember(type, page)
save(tracking); deliver(page)
// 3. from then on, repeat while result.hasMore:
val result = bridge.changes(connection, tracking, type)
save(tracking.remember(type, result.page))                   // before sending
deliver(result.page)
tracking = result.tracking; save(tracking)                   // only after the backend accepted it
```

- `connection` is the tenant, subject and consent grant. Tracking stops if one of them, or an allowed source, changes.
- **Save before you send.** Otherwise, if the app stops after sending, the deletion of a record it just sent is never
  reported.
- **Continue, do not restart.** Call `startTracking` only for a new type or when tracking ended, not at every launch. Pass
  the stored tracking as `previous`, so that records delivered earlier are still recognised when they are deleted.
- Check `result.page.status`. After `TRACKING_EXPIRED`, `SELECTION_CHANGED`, `NOT_TRACKED` or `PERMISSION_DENIED`, start
  again at step 1 once access is back. The bridge also ends tracking that was last up to date more than 29 days ago:
  Android drops changes after 30 days and does not always say so.
- **After such a restart, your backend must catch up,** because deletions made in between are not reported:
  - Replace what it stored for the window you read again. The envelope does not say which window that was, so send the
    type, start and end yourself.
  - If `historyMayBeTruncated` is true, do not replace anything older than the first 30 days it can serve. Records that
    are missing there may still exist.
  - Stored records older than the window cannot be checked. Read a longer window or delete them.
- To continue after an app restart, keep `tracking.encode()` in app-private storage and exclude it from backups. It
  contains record IDs and tokens, so never send or log it. It grows with every delivered record. Delete it when the user
  disconnects.
- Call `remember` and `changes` for one tracking object one after the other, not in parallel.
- If you choose the phone's own records, Health Connect also returns other apps' changes. The bridge drops them before
  mapping and reports only how many (`excludedByOrigin`). Say so in your consent text.
- If a person uses two phones, an app that syncs the same record to both can give it the same ID on each. A deletion on
  one phone then also matches the copy from the other.
- A distance changed after a run was delivered does not produce a change for the run.

## Build and test

Run these from the repository root with the development dependencies installed:

```bash
python tooling/native_checks.py ios        # needs macOS and Xcode 27 or later
python tooling/native_checks.py ios-ui     # needs macOS and Xcode; creates and deletes its own simulator
python tooling/native_checks.py android    # needs the Android SDK and JDK 17 or later
python tooling/native_checks.py emulator   # needs one running emulator and the android step first
```

Checked with Xcode 27.3 and Swift 6.4.4, and with Gradle 9.6.0, Android Gradle Plugin 9.5.3 and JDK 25. Set
`JAVA_HOME` if your default Java is older. The script downloads the Gradle version pinned in
`android/gradle/wrapper/gradle-wrapper.properties` and checks its SHA-256; no wrapper JAR is committed. Results are
written to `build/native/evidence/`.

These steps are not part of hosted CI. CI tests the Python receiver against envelopes the native tests produced
(`tests/fixtures/native_handoff/`). Refresh those after a change to either bridge with
`python tooling/native_checks.py ios android --update-golden`.

## iOS test app

`ios/TestApp/KorasBridgeTestApp.xcodeproj` lets you select sources and shows the number of records per type, never values. In a simulator it
can add synthetic samples; that code is left out of device builds.

To run it on an iPhone:

1. Open the project in Xcode, select the app target, and choose your team under **Signing & Capabilities**.
2. Change the bundle identifier to one you control. Xcode then registers an App ID with HealthKit in that Apple
   account.
3. Follow the [phone test](../docs/implementation/iphone-device-test.md#how-to-do-the-phone-test).

Do not commit the team ID, a provisioning profile, or screenshots that show health data.

## Android test app

`android/testapp` is a developer app. It declares read permissions only and has no internet permission. It shows availability, granted
permissions and record counts.

To run it on a phone:

1. Turn on developer options and USB debugging, connect the phone and accept the prompt.
2. Open `android/` in Android Studio, select `testapp` and run it on the phone.
3. Follow the [phone test](../docs/implementation/android-device-test.md#how-to-repeat-the-phone-test).

Do not run the instrumentation tests on a personal phone, and do not install `android/testwriter` there: they write and
delete synthetic records. The `emulator` step refuses physical devices, and the writer does nothing outside an emulator.

## Samsung Health

Samsung's library stays a private dependency of your app. To connect it:

1. Read and accept Samsung's licence yourself, then download the Samsung Health Data SDK from Samsung's developer site.
2. Put the library in your private app project, never in this repository or in a public artifact or cache.
3. Implement `SamsungHealthReader` in that project and pass it to `SamsungHealthBridge`.
4. Test on a physical Galaxy phone with Samsung Health developer mode set to data read. Samsung does not support
   emulators.
5. Register as a Samsung partner before you distribute the app. Developer mode is not an approval.

Each record must name the app that wrote it. We have not confirmed that Samsung's SDK provides this. If it does not,
the bridge refuses the records.
