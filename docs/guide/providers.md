# Providers and status labels

No live provider is enabled in this SDK. Status labels:

| Label | Meaning |
|---|---|
| **Synthetic** | Fabricated test data only (`synthetic`) |
| **Offline file** | User-supplied files (`file.gpx`, `file.tcx`, `file.csv`, `file.json`; `file.fit` is disabled pending the FIT licence review) |
| **Blocked — external permission** | Agreement, entitlement, field matrix or sandbox not established |
| **Blocked — environment** | Tested in a simulator or emulator only (Samsung: with a fake reader); device test outstanding |
| **Policy hold** | Not implemented or activated pending legal and owner reconsideration |

| Feature | Provider | Label |
|---|---|---|
| HC-SDK-001 | Garmin | Blocked — external permission |
| HC-SDK-002 | Strava | Policy hold |
| HC-SDK-003 | Apple HealthKit | Blocked — environment and permission |
| HC-SDK-004 | Android Health Connect | Blocked — environment and permission |
| HC-SDK-005 | Fitbit (Google Health API) | Blocked — external permission |
| HC-SDK-006 | WHOOP | Blocked — external permission |
| HC-SDK-007 | Oura | Policy hold |
| HC-SDK-008 | Polar | Blocked — external permission |
| HC-SDK-009 | COROS | Blocked — external permission |
| HC-SDK-010 | Samsung Health | Blocked — environment and permission |
| HC-SDK-011 | Suunto | Blocked — external permission |

Provider names identify interoperability targets only and imply no partnership or endorsement. See
[the compliance matrix](../implementation/provider-compliance-matrix.md) for the review behind these labels.

## On-device sources

The HealthKit, Health Connect and Samsung bridges hand signed envelopes to `NativeHandoffReceiver`. See the
[native guide](../../mobile/README.md) for setup and test apps. Records are accepted only from writing apps you list:

```python
receiver = NativeHandoffReceiver(sdk, key, allowed_origins={"com.example.tracker"})
```

The list is empty by default, so nothing gets in until you decide. Strava and Oura apps cannot be listed.

For records the Android phone made itself, such as steps, list `com.android.healthconnect.phone`. The app must also ask
the user first ([how to](../../mobile/README.md#reading-the-android-phones-own-records)).

## Onboarding a provider

Provider accounts, approvals and credentials are handled by the owner outside the codebase. See
[provider onboarding](provider-onboarding/README.md) for the tracker, credential requirements and the
activation checklist. No provider can be activated until its rights are verified and recorded.
