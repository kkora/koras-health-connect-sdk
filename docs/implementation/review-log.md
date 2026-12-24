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

| Finding | Severity | Disposition |
|---|---|---|
| Parsers raised untyped exceptions | HIGH | Fixed: every parser failure maps to a typed SDK error |
| One bad sample discarded the whole workout | HIGH | Fixed: `sanitize_samples` drops samples individually with diagnostics |
| Conflicting versions were lost | HIGH | Fixed: the incoming version is retained, `accept_conflict` added, and runs report `COMPLETED_WITH_CONFLICTS` |
| FIT decompression amplification | HIGH | Fixed: byte, record and element limits are enforced while decoding |
| XML and CSV fully loaded into memory | MEDIUM | Fixed: `iterparse` with element counting, and a CSV reader row budget |
| FIT and TCX decoding filled in values the file did not contain | MEDIUM | Fixed: missing means missing |
| Fuzz and path-traversal tests were weak | MEDIUM | Fixed: tests strengthened |

## Waves 3 and 4 (metrics, sync, auth, connections): independent review at 7707164

| ID | Finding | Severity | Disposition | Commit |
|---|---|---|---|---|
| H1 | Incremental watermark skipped late or unread records; `reset()` unaudited | HIGH | Fixed: pending vs committed watermark, lookback (L-09), authorized and audited reset | 35564a8, 382d67a |
| H2 | Cloud adapter truncated records while advancing the cursor | HIGH | Fixed: the page fails instead | e5b1f98 |
| H3 | Schedule lock allowed double runs (TTL not renewed, release without owner) | HIGH | Fixed: owner-token lease, renewed between pages, cancelled when lost | 3088ac4 |
| M1 | Held families reachable as `stravaapi`, `ouraring` and similar | MEDIUM | Fixed: prefix matching (TD-11) | 41c512e |
| M2 | MockTransport recorded the revoked token in plain text | MEDIUM | Fixed: allow-list masking | 41c512e |
| M3 | Consent revocation left accounts bound, skipped upstream revocation, wrote no audit event | MEDIUM | Fixed: unbind, then local revoke, then upstream revoke, then audit | 41c512e, 0de1801, 91d467a |
| M4 | Upstream revocation gated by the data-deletion permission and consent; refresh token not revoked | MEDIUM | Fixed: dedicated gate (TD-10); refresh and access tokens are both revoked, and each is attempted | 41c512e |
| M5 | Backfill ignored the declared history window; quota checked only between windows | MEDIUM | Fixed: history clamp and a page budget for each run | 3088ac4 |
| M6 | `register()` re-activated a revoked connection | MEDIUM | Fixed: only `reconnect()` can restore one | 41c512e |
| W1 | `daily_totals` accepted any window length and raised on duplicates | LOW–MEDIUM | Fixed: only single-day SUM windows count; conflicts are returned | f12465d |
| W2 | Impossible values (negative HRV, VO2 max, energy, distance) passed as VALID | LOW–MEDIUM | Fixed: plausible ranges added | f12465d |
| W3 | `comparable()` treated observations with no method as equal | LOW–MEDIUM | Fixed: also compares kind and aggregation | f12465d |
| W4 | CSV scale and context stamped on rows of any metric | LOW–MEDIUM | Fixed: allowed for single-metric mappings only | cd5f82f |
| T1 | String `expires_in`, comma-separated scopes, no forced refresh after a 401 | LOW–MEDIUM | Fixed | aa2747c |
| — | Pending OAuth states never purged | Minor | Fixed: purged, with per-principal and global caps | aa2747c, bb4304a, cd5f82f |
| — | A state is consumed before the fingerprint check | Minor | Not changed, on purpose: consuming a state presented from the wrong context fails closed (the user restarts the flow) | — |

## Automated security reviews (after each commit)

Findings after the W3/W4 work covered:

- Connection manager: reconnect race, re-registration, revocation ordering, token-read and audit failures stopping revocation of sibling connections, and raw-token memory.
- Native handoff receiver: replay, freshness, deletion-only envelopes and per-category consent.
- Sync engine: reset audit ordering and gating of `reset_plan`.
- OAuth pending-flow quotas.

All were fixed with regression tests in the commits listed above.
