# Review log

This log records the independent reviews of each implementation wave and what was done with every finding. Each review was run locally by a separate reviewer agent working from the code, not from the implementer's summary. Automated security reviews also ran after many commits; their findings were handled the same way and are summarised at the end.

Every fix has a regression test. Most live in `tests/security/test_independent_review_w*_regressions.py`; the rest sit in the feature test file they belong to.

A local review is not a security audit, a penetration test or a provider's review.

## Wave 1 (core, privacy and policy): independent review

| Finding | Severity | Disposition |
|---|---|---|
| Access decisions could be forged or reused outside their context | HIGH | Fixed: decisions are HMAC-sealed with separate seal and binding keys, and reads bind to an `AuthorizedReadRequest` |
| AI disclosure and export skipped retention and audit | HIGH | Fixed: both pass retention, audit and `disclosure_projection` |
| An extension namespace check could be bypassed | MEDIUM | Fixed |
| Gaps in the revocation protocol (operations in flight) | MEDIUM | Fixed: cancellation tokens and cleanup tasks per grant version |
| Held provider families reachable through variant IDs | MEDIUM | Fixed by splitting on punctuation; widened later to prefix matching (TD-11) |
| Contract suite too weak to catch a non-compliant adapter | MEDIUM | Fixed |
| Record ID collisions across scopes | MEDIUM | Fixed: UUIDv5 over JSON-encoded scoped parts (TD-02) |
| A consumer consent store can re-insert a revoked grant version | LOW | Accepted residual risk, recorded as L-11 |

## Wave 2 (file import and normalization): independent review

The FIT findings below concern the decoder that now lives only on the local branch `local/fit-implementation` (see [fit-licensing.md](fit-licensing.md)).

| Finding | Severity | Disposition |
|---|---|---|
| Parsers raised untyped exceptions | HIGH | Fixed: every parser failure maps to a typed SDK error |
| One bad sample discarded the whole workout | HIGH | Fixed: `sanitize_samples` drops samples individually with diagnostics |
| Conflicting versions were lost | HIGH | Fixed: the incoming version is retained, `accept_conflict` added, and runs report `COMPLETED_WITH_CONFLICTS` |
| FIT decompression amplification | HIGH | Fixed: byte, record and element limits are enforced while decoding |
| XML and CSV fully loaded into memory | MEDIUM | Fixed: `iterparse` with element counting, and a CSV reader row budget |
| FIT and TCX decoding filled in values the file did not contain | MEDIUM | Fixed: missing means missing |
| Fuzz and path-traversal tests were weak | MEDIUM | Fixed: tests strengthened |

## Waves 3 and 4 (metrics, sync, auth, connections): independent review at dd878d2

| ID | Finding | Severity | Disposition | Commit |
| --- | --- | --- | --- | --- |
| H1 | Incremental watermark skipped late or unread records; `reset()` unaudited | HIGH | Fixed: pending vs committed watermark, lookback (L-09), authorized and audited reset | 812dc2c, 3437449 |
| H2 | Cloud adapter truncated records while advancing the cursor | HIGH | Fixed: the page fails instead | 5605639 |
| H3 | Schedule lock allowed double runs (TTL not renewed, release without owner) | HIGH | Fixed: owner-token lease, renewed between pages, cancelled when lost | 5d7343d |
| M1 | Held families reachable as `stravaapi`, `ouraring` and similar | MEDIUM | Fixed: prefix matching (TD-11) | 293d551 |
| M2 | MockTransport recorded the revoked token in plain text | MEDIUM | Fixed: allow-list masking | 293d551 |
| M3 | Consent revocation left accounts bound, skipped upstream revocation, wrote no audit event | MEDIUM | Fixed: unbind, then local revoke, then upstream revoke, then audit | 293d551, e31ae4c, e04f283 |
| M4 | Upstream revocation gated by the data-deletion permission and consent; refresh token not revoked | MEDIUM | Fixed: dedicated gate (TD-10); refresh and access tokens are both revoked, and each is attempted | 293d551 |
| M5 | Backfill ignored the declared history window; quota checked only between windows | MEDIUM | Fixed: history clamp and a page budget for each run | 5d7343d |
| M6 | `register()` re-activated a revoked connection | MEDIUM | Fixed: only `reconnect()` can restore one | 293d551 |
| W1 | `daily_totals` accepted any window length and raised on duplicates | LOW–MEDIUM | Fixed: only single-day SUM windows count; conflicts are returned | edbff36 |
| W2 | Impossible values (negative HRV, VO2 max, energy, distance) passed as VALID | LOW–MEDIUM | Fixed: plausible ranges added | edbff36 |
| W3 | `comparable()` treated observations with no method as equal | LOW–MEDIUM | Fixed: also compares kind and aggregation | edbff36 |
| W4 | CSV scale and context stamped on rows of any metric | LOW–MEDIUM | Fixed: allowed for single-metric mappings only | 34b760d |
| T1 | String `expires_in`, comma-separated scopes, no forced refresh after a 401 | LOW–MEDIUM | Fixed | ed083de |
| — | Pending OAuth states never purged | Minor | Fixed: purged, with per-principal and global caps | ed083de, 8ccf16a, 34b760d |
| — | A state is consumed before the fingerprint check | Minor | Not changed, on purpose: consuming a state presented from the wrong context fails closed (the user restarts the flow) | — |

## Automated security reviews (after each commit)

Findings after the W3/W4 work covered:

- Connection manager: reconnect race, re-registration, revocation ordering, token-read and audit failures stopping revocation of sibling connections, and raw-token memory.
- Native handoff receiver: replay, freshness, deletion-only envelopes and per-category consent.
- Sync engine: reset audit ordering and gating of `reset_plan`.
- OAuth pending-flow quotas.

All were fixed with regression tests in the commits listed above.

## Final independent review (dd878d2..b5cc54b)

No HIGH findings.

| ID | Finding | Severity | Disposition | Commit |
| --- | --- | --- | --- | --- |
| M1 | A second OAuth flow on a CONNECTED connection overwrote its token, bypassing the reconnect account and consent checks; a rejected reconnect then deleted the overwritten token | MEDIUM | Fixed: a completed flow never overwrites a stored token; REAUTH_REQUIRED drops the unusable token; three tests that encoded the bug were corrected | 2aa8fe8 |
| M2 | `revoke()` left the connection CONNECTED when the token store failed | MEDIUM | Fixed: REVOKED is set in a `finally` block; `access_token` re-checks the state under the connection lock | 2aa8fe8, this commit |
| L1 | Two requests rejected on the same token triggered two refreshes | LOW | Fixed: each caller's last token is remembered per thread | 2aa8fe8 |
| L2 | A rejected reconnect downgraded REVOKED to REAUTH_REQUIRED | LOW | Fixed | 2aa8fe8 |
| L3 | The handoff replay guard burns an `envelope_id` before authorization | LOW | Accepted and documented (L-14): fails closed | — |
| L4 | Secret scan reported 0 findings for a missing directory, and skipped `build/` inside artifacts | LOW | Fixed: exit 2 for a missing directory; artifacts are scanned without skips | this commit |
| L5 | Conformance validator passed when the baseline commit was missing | LOW | Fixed: fails unless `--allow-missing-baseline` is given; the evidence-ledger caveat is documented in the validator | this commit |
| L6 | Backfill windows outside the history window disappeared silently | LOW | Fixed: reported as `windows_outside_history` | this commit |
| L7 | Newman runner piped unread server stderr; report redaction could be skipped by an early exit | LOW | Fixed: stderr goes to DEVNULL; redaction runs in `finally` | this commit |


## Pre-push review (d16e931..e08e53b)

No HIGH findings.

| ID | Finding | Severity | Disposition |
| --- | --- | --- | --- |
| M1 | The conformance gate accepted a stale evidence ledger that still listed deleted FIT tests | MEDIUM | Fixed: the validator requires every ledger test to exist; registers regenerated from a fresh run |
| M2 | The final report, the acceptance record and TRACEABILITY.md still showed FIT import working | MEDIUM | Fixed: regenerated or rewritten |
| L1 | Package keywords advertised `fit` | LOW | Fixed |
| L2 | An importer comment said every file format had an approved policy | LOW | Fixed |
| L3 | One historical commit message described FIT code that is not in its diff; FIT sport-label strings remained in history | LOW | Fixed by rewording the message and removing the labels from the unpushed history |
| L4 | Validator regex missed `httpx2` and stdlib network clients | LOW | Fixed |
| L5 | CI checkout persisted credentials | LOW | Fixed: `persist-credentials: false` |

## Provider integration branch (from 3dc3c11)

Three separate reviewer agents read the diff: native bridges and tooling; Python policy, privacy and security; documentation,
licensing and disclosure. No CRITICAL findings and no route for Strava or Oura data past an allowlist. Provider adapters
and OAuth code were not changed on this branch.

| Finding | Severity | Disposition |
| --- | --- | --- |
| Emulator evidence had been overwritten by a parallel run | HIGH | Fixed: one evidence file per step; all native checks run again |
| The integration report cited a missing entry in this log, and the registers were out of date | HIGH | Fixed: this entry; registers regenerated |
| A rejected envelope could print health data and the writing app in a traceback | MEDIUM | Fixed: validation errors are no longer chained; tested with full tracebacks and logs |
| Health Connect rate-limit and internal errors left the bridge with the platform's message | MEDIUM | Fixed: every failure maps to a reason; cancellation still passes through |
| A run's distance could be too low when distance records cross its start or end | MEDIUM | Fixed: reported as unknown |
| An updated heart-rate series can leave old samples in the consumer's store | MEDIUM | Documented: consumers replace everything stored under the record ID ([native guide](../../mobile/README.md)) |
| The Samsung interface could cut off a page without saying so | MEDIUM | Fixed: the reader returns a page token |
| iOS paging, origin filtering and deletions were untested against HealthKit | MEDIUM | Fixed: covered by the simulator flow |
| A failed native check could leave an older "passed" result behind | MEDIUM | Fixed: old results are removed first, and any error is recorded as a failure |
| Provider terms, prerequisites and owner details were imprecise, stale or unnecessary in public documents | MEDIUM | Fixed |
| Look-alike letters, invisible characters and embedded names were accepted in the allowlist | LOW | Fixed for ASCII form and for `strava` anywhere; the limit for `oura` is recorded in ADR-015 |
| The receiver stored the origin as sent, and could keep an Apple device UUID | LOW | Fixed: one canonical spelling without the UUID |
| Odd signatures and deeply nested JSON raised untyped errors (predates this branch) | LOW | Fixed |
| Permission lost between pages looked like the end; Android origin matching differed between reads and changes; unsupported devices could not be reported | LOW | Fixed |
| Golden files could come from an older run; a run without tests could count as passed | LOW | Fixed |
| The order of token, read and resync, and the scope of an iOS anchor, were not documented | LOW | Documented |
| The iOS timeout depends on HealthKit reacting to cancellation | LOW | Documented in the code; not proven either way |
| Deletion notices can contain IDs of records from refused apps | INFO | Documented in ADR-015: platforms do not name the app |

## Android change tracking (2026-12-26)

An AI reviewer that had not written the code read the change before it was committed. This is not the independent
acceptance review.

| Finding | Severity | Disposition |
|---|---|---|
| A record deleted and written again under the same ID was reported as deleted, and its later deletion was lost | HIGH | Fixed; confirmed against the real service on an emulator |
| Deletions during a gap in tracking are not found for records older than the window that is read again | MEDIUM | Documented in the native guide: read a longer window or delete them |
| After permission was lost and granted again, the backend got no resync signal | MEDIUM | Fixed: an untracked type reports `resyncRequired` |
| A heart-rate series that spans two envelopes could lose samples when old ones are deleted | MEDIUM | Documented: delete old samples only when index 0 arrives |
| Test app: rotating the screen while tracking starts kept an incomplete starting point | LOW | Fixed: tracking is kept only after every window was read |
| A distance changed after a run was delivered produces no change for the run | INFO | Documented in the native guide |

## HC-SDK-004 closure review (2026-12-26)

Two AI reviewers that had not written the code read the branch: one for implementation and security, one for privacy,
provider policy and status. This does not replace a review by an independent person, which is still open.

| Finding | Severity | Disposition |
|---|---|---|
| After more than 30 days, Android may drop changes without reporting the token as expired, so deletions were lost silently | HIGH | Fixed after checking Android's source code: tracking older than 29 days ends with a resync. Not reproduced on a real service |
| The deletion of a record was lost if the app stopped between sending it and saving its state | MEDIUM | Fixed in the guide: save before sending; regression test |
| Restarting tracking forgot all records delivered before | MEDIUM | Fixed: their IDs are kept for the same connection and sources |
| Background scope was never checked, and a refused background read looked like a missing permission | MEDIUM | Fixed: `scopes()` and `BACKGROUND_NOT_ALLOWED` |
| The backend cannot see that a page belongs to a resync, or which window | MEDIUM | Documented (L-20): the app must send it. Candidate for a later handoff version |
| The consent text did not say that other apps' changes are received and dropped | MEDIUM | Fixed in the test app, ADR-015 and the guide |
| Status sources still named the phone test as the blocker | MEDIUM | Fixed: BLOCKED_EXTERNAL_PERMISSION in the register and catalog |
| The phone record named no tested build | MEDIUM | Recorded as unknown. The owner later repeated the seven affected tests with the updated app; all passed |
| No approval of the phone test was on record | MEDIUM | The record says the owner did it and that it approves nothing else |
| Heart-rate samples in several envelopes need processing in order | LOW | Documented (L-21) |
| A deletion can match the same record from the person's second phone | LOW | Documented (L-23) |
| One granted type without consent blocks all deletion notices | LOW | Fails closed on purpose; documented |
| Tracking state only grows | LOW | Documented (L-22) |
| The phone model was named, test dates differed, and texts omitted change tracking | LOW | Fixed |
| Isolation from another app's deletions was shown only with a fake | INFO | Fixed: a second writing app on the emulator |
| Mapped tests in the register are Python tests only | INFO | Kotlin, emulator and phone results are in the [device record](android-device-test.md) |

**The two backend limitations** (L-20 and L-21): the implementation reviewer found that both are consumer duties that follow from
what Health Connect reports. They do not break isolation and do not block the SDK feature. Any backend that uses the bridge must
implement them before it is accepted.

## HC-SDK-003 source selection and change tracking review (2026-12-26)

An AI reviewer that had not written the code read the change before it was committed. This is not the independent acceptance
review, which is still open.

| Finding | Severity | Disposition |
|---|---|---|
| Limited history sharing (iOS 27) was not noticed; sharing more later would have skipped the older records | HIGH | Fixed: `readableFrom`, and a resync when it moves back; the first part is confirmed in the simulator |
| The anchor could move past samples written while reading was switched off | HIGH | Fixed: only a readable sample of another selected app or device moves it. One case remains and is in ADR-015 |
| Test app: a type that was switched off was still read by change tracking | MEDIUM | Fixed; checked in the simulator. `stop` is now public |
| Records whose delivery was never confirmed had no age limit | MEDIUM | Fixed: the 30 days count from the start |
| Change tracking queried sources that HealthKit does not list | MEDIUM | Fixed: `sourceNotFound` without a query |
| Quiet types lost tracking every 30 days | MEDIUM | Fixed: a readable sample in the window renews it |
| Calls for two types from the same tracking value lose data | MEDIUM | Documented in the code and the guide |
| Reading switched off between two pages looked like a complete read | MEDIUM | Fixed: `sourceNotFound` on the later page |
| `com.apple.health` changed its meaning but the bridge kept its version | LOW | Fixed: bridge version 0.3.0; no bridge was ever released |
| The number of withheld apps could be too low; one comment was wrong | LOW | Fixed |
| Unclear whether HealthKit filters deletions, and whether a new anchor still returns them | — | Measured in the simulator: it filters neither by source nor by date, and a new anchor returns them |
