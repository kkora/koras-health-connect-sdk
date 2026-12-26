# ADR-015 — Record origin policy for on-device sources

Status: Accepted (local engineering).

## Context

HealthKit, Health Connect and Samsung Health are shared stores: any app the user allows can write to them, including
the Strava and Oura apps and the apps of providers whose terms have not been cleared. The source policy for
`apple_healthkit` says nothing about who wrote a record. Handoff version 1.0 did not carry the writing app at all, so
held provider data could have entered through a phone without anyone noticing.

## Decision

1. Handoff version 1.1 adds `source_origin`: the bundle ID or package name of the writing app.
2. `NativeHandoffReceiver` takes `allowed_origins`, which is empty by default. Records with a missing or unlisted origin
   are refused, with the issue `ORIGIN_MISSING` or `ORIGIN_NOT_ALLOWED`.
3. Origins in a held family are refused with `ORIGIN_POLICY_HOLD`. Listing one is a configuration error. This uses the
   same matching as held source IDs (TD-11), applied to every part of the identifier.
4. The bridges apply the same rule on the device, so refused health data never leaves it. The receiver does not trust
   that and checks again.
5. The accepted origin is kept in the record's lineage (`origin:<id>`).
6. Apple names its own sources `com.apple.health.<device UUID>`. The UUID identifies a device and never leaves it
   (changed 2026-12-26; point 10). `com.apple.health`, in any spelling, now means only the Health app, whose values are
   typed in by hand.
7. Only plain ASCII identifiers are valid, which rules out look-alike letters and invisible characters. The receiver
   stores one lower-case spelling.
8. The phone's own records, such as its step counter, need an explicit choice (added 2026-12-26). Android names that
   source with an identifier that differs per phone and per app and must not be hard-coded.
   - `NativePhoneSource.resolve()` asks Health Connect for the identifier each time. It needs Android 14 with SDK
     extension 22 and at least one read permission. There is no fallback to unfiltered or aggregated reads.
   - The app passes the result to `OriginPolicy` only after the user has agreed. The filter then matches the exact
     identifier.
   - The identifier stays on the phone. Records leave with the origin `com.android.healthconnect.phone`, which the
     receiver must also allow. The receiver shortens the full form too, in case a bridge sends it.
   - An empty page says why it is empty (`ReadStatus`), so a refused read cannot pass for a real zero.
9. Change tracking follows the same rules (added 2026-12-26). Health Connect reports a deletion as a bare ID, without the
   type or the writing app.
   - `ChangeTracking` keeps the IDs of delivered records on the device. Only their deletions are reported.
   - It is bound to the tenant, subject, consent grant and allowed sources. If one of them changes, it cannot continue.
   - Each type has its own token, as Android recommends. An expired token, a missing permission or a gap of more than 29
     days ends tracking of that type, and it never resumes by itself. The IDs of delivered records are kept.
   - Health Connect filters changes by app before the bridge does. For the phone's own records only the bridge filters,
     because Android does not document whether its filter accepts the phone's identifier. Other apps' changes, held apps
     included, are then in the app's memory for a moment. They are counted and dropped before mapping, and the consent
     text has to say so.
   - On the receiver, `HandoffResult.deletes(record)` matches a notice only within the same tenant, subject and source.
10. On iOS the user chooses the sources (added 2026-12-26).
    - `discoverSources` lists who wrote the requested types, once read access was requested. Sources on hold are counted, never
      offered. A `HealthSource` comes only from HealthKit, so none can be built from a name or a prefix.
    - Only `com.apple.health.` followed by exactly one UUID counts as an Apple device. HealthKit does not say whether it is an
      iPhone or a Watch, so the user decides by the name shown on the screen.
    - Queries are limited to the chosen sources, and every sample's source is checked again. If nothing is chosen, or HealthKit
      does not list the choice, no sample is requested. Values typed in under a device's name are refused.
    - A device's records leave with the label `com.apple.health.source-<16 hex digits>`, a hash of tenant, subject and
      identifier. Two devices therefore stay apart, while the label does not show the identifier or that two people share a
      device. The receiver admits labels through the entry `com.apple.health.source` or one full label. It refuses the raw
      form, because dropping the UUID would merge different devices into one origin.
    - The label is a pseudonym, not anonymous: treat it as personal data.
11. Change tracking on iOS follows point 9, with one HealthKit anchor per type (added 2026-12-26).
    - HealthKit reports deletions of every app and any date, whatever the query asks for (seen on iOS 27.3, not documented). It
      gives only an ID. The IDs of delivered records are the only filter, and the consent text should say that the app receives
      such IDs.
    - While reading is switched off, HealthKit answers as if nothing had changed. The anchor therefore moves only after a sample
      of a selected source, other than the app's own, was seen. If none is seen for 30 days, tracking ends. The 30 days are our
      choice, because Apple says only that deletion notices can disappear at any time.
    - From iOS 27 on, a user can share only recent history. The bridge reports where it starts (`readableFrom`) and ends
      tracking if the user later shares more.

## Compatibility

The field is optional in the schema, and version 1.0 envelopes are still accepted and parsed. Their records are
refused because they have no origin. That is an intended behaviour change: no native bridge was ever released.

## Review of the source policy capabilities

Permission to retrieve data and permission to use it downstream are already separate checks. Everything is denied
unless a policy allows it, and consent is required as well.

| Capability | Where it is controlled |
|---|---|
| Retrieval; live or production access | `status`, `live_access`, `allow_network` and `enabled_live_providers` together |
| Display to the user | purpose and destination `DISPLAY` / `USER_DISPLAY` |
| Storage and retention | purpose `SYNC`, destination `CONSUMER_STORAGE`, `retention_max_age_days` |
| Export | `export_allowed` |
| Analytics, derived metrics, combining sources | purpose `ANALYTICS`; merging across sources is opt-in per source (HC-SDK-057) |
| Disclosure to third parties | `redistribution_allowed` |
| Any AI use, including through MCP | purpose `AI_DISCLOSURE`, destination `AI_ASSISTANT`, `ai_disclosure_categories` |
| Commercial distribution | not a runtime setting: a rights question for the [activation checklist](../../guide/provider-onboarding/provider-activation-checklist.md) (A2) |

No fields were added for AI inference, AI training, embeddings or MCP. The SDK performs none of them, no catalogued
provider has any of them approved, and all of them are denied by the single AI gate. **An allowed AI disclosure means
passing the listed fields to an assistant for that request. It never means permission to train, embed or index.** If a
provider approves one of these uses but not another, the gate must be split before that provider is activated.

## Limits

- An app that copies held data and writes it under its own identifier cannot be detected. Only allow apps whose data
  you know the origin of.
- `strava` is held anywhere in an identifier. `oura` is held only at the start of a part or of the whole identifier,
  because it occurs inside ordinary words. An app such as `net.getoura` is therefore refused only because it is unlisted.
- Older phone steps can be stored under the origin `android`. They are not included, because that name does not say which
  phone or component wrote them.
- Android recommends aggregated reads for steps. The bridge reads single records, so that each one keeps its origin.
  Totals can therefore differ from the Health Connect app.
- On Android, the bridge cannot notice that access was removed and granted again before the app next reads changes.
- An iOS app that writes samples itself and selects itself together with other sources can miss changes: if a full page holds
  only its own samples while reading is switched off, the anchor still has to move on.
- The writing app is reported by the operating system. The SDK cannot verify it independently.
- `source_id` and lineage stay on normalized records, but policy cannot follow data once the consumer has stored it.
