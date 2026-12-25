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
6. Apple names its own sources `com.apple.health.<device UUID>`. The UUID identifies a device, so both the bridge and the
   receiver remove it.
7. Only plain ASCII identifiers are valid, which rules out look-alike letters and invisible characters. The receiver
   stores one lower-case spelling.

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
- Deletion notices carry only a record ID. They can include IDs of records from refused apps.
- The writing app is reported by the operating system. The SDK cannot verify it independently.
- `source_id` and lineage stay on normalized records, but policy cannot follow data once the consumer has stored it.
