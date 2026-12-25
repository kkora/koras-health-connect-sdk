# Provider capability matrix

What each provider publicly offers for each onboarding category, and what this package templates. It is built from
official public documentation checked on 2026-12-24. Nothing is assumed: where a provider does not publish a
capability, the cell says so.

## Legend

| Code | Meaning |
|---|---|
| **T** | Request template included (runs manually; gated providers skip it until approval is recorded) |
| **D** | Publicly documented by the provider, but deliberately **not** templated (write operation, extra scope, or project-level setup) |
| **P** | Documented only in partner-gated material; not publicly verifiable, not templated |
| **N** | Native on-device API: tested on a physical device, not through Postman |
| **–** | Not offered according to the provider's public documentation |
| **?** | Not determinable from public documentation |
| **H** | Policy hold: not assessed for use; no request may exist |

## Cloud providers

Columns, in order:

- **Garmin business** (HC-SDK-001);
- **Garmin Personal**: private, noncommercial, not an SDK feature;
- **Google Health** (HC-SDK-005);
- **WHOOP** (HC-SDK-006);
- **Polar** (HC-SDK-008);
- **Suunto** (HC-SDK-011);
- **COROS** (HC-SDK-009).

| Category | Garmin business | Garmin Personal | Google Health | WHOOP | Polar | Suunto | COROS |
|---|---|---|---|---|---|---|---|
| Authentication and authorization | T OAuth2 PKCE | T API key | T OAuth2 PKCE | T OAuth2 | T OAuth2 | T OAuth2 + subscription key | P |
| Token generation | T (helper) | T key→token | T (helper) | T (helper) | T (helper) | T (helper) | P |
| Token refresh | D refresh grant (helper auto-refresh) | – no refresh token; re-exchange | T | D `offline` scope (helper auto-refresh) | – tokens do not expire | D | P |
| Token revocation | D `DELETE …/user/registration` (write) | D delete key in Garmin Connect | T | D `DELETE /v2/user/access` (write) | D `DELETE /v3/users/{id}` (write) | ? | P |
| Account identity | T user ID | ? | T `users/me/identity` | T `user_id` in basic profile | D user info (after registration) | ? | P |
| User profile | ? | D profile settings (not in tested set) | T `users/me/profile` | T basic profile, body measurement | T physical info | ? | P |
| Device information | ? | ? | D `pairedDevices` (needs settings scope) | – | ? | ? | P |
| Activities | P | T activity list | T `exercise` | T workouts | T exercises, daily activity | T `/v2/workouts` | P |
| Steps and movement | P | T in daily summaries | T `steps`, `distance` | – | T daily activity | P | P |
| Heart rate | P | T daily heart rate | T `heart-rate` | – (no continuous HR endpoint) | T continuous HR | P | P |
| Resting heart rate | P | ? (not separately verified) | T `daily-resting-heart-rate` | T in recovery | ? | P | P |
| Sleep | P | T sleep summaries | T `sleep` | T sleep | T sleep | P | P |
| HRV | P | T HRV | T `daily-heart-rate-variability` | T in recovery | T Nightly Recharge | P | P |
| VO2 max | P | T MaxMet | T `daily-vo2-max` | – | ? | P | P |
| Recovery | – | – | – | T recovery | T Nightly Recharge | P | P |
| Stress | P | T stress | – | – (strain is not stress) | – | P | P |
| Calories | P | ? (daily summaries; not verified) | T `total-calories` roll-up | T cycle energy | T daily activity | P | P |
| Body Battery or equivalent | ? | T Body Battery | – | – (recovery is not equivalent) | – | P | P |
| Pagination | ? | T offset (`start`/`limit`) | T `pageToken` | T `nextToken` | – (date-based) | P | P |
| Date-range filtering | P | T | T AIP-160 `filter` | T `start`/`end` | T `from`/`to` | P | P |
| Historical synchronization | P backfill (Enterprise) | T bounded windows | T bounded windows, `reconcile`, all sources | T bounded windows | D 30-day exercise window | P | P |
| Webhooks | P push/ping | – | D project subscribers | D (HMAC, `X-WHOOP-Signature`) | D (writes; `Polar-Webhook-Signature`) | ? | P |
| API error handling | T generic | T generic | T google.rpc.Status | T generic | T generic | T generic | – |

## Native, held and licensing items

| Category | Apple HealthKit (003) | Android Health Connect (004) | Samsung Health (010) | Strava (002) | Oura (007) | FIT (012) |
|---|---|---|---|---|---|---|
| Authorization | N per-type read authorization | N `READ_*` permissions | N SDK permissions + partner registration | H | H | – licence only |
| Activities | N workouts | N exercise sessions | N exercise | H | H | – |
| Steps | N | N | N | H | H | – |
| Heart rate / resting HR | N | N | N heart rate; resting ? | H | H | – |
| Sleep | N | N | N | H | H | – |
| HRV | N | N | ? | H | H | – |
| VO2 max | N | N | ? | H | H | – |
| Calories | N | N | N | H | H | – |
| Recovery / stress / Body Battery | – | – | ? | H | H | – |
| Historical synchronization | N | N (30 days without history permission; change tokens) | N | H | H | – |
| Postman requests | none | none | none | none (hold) | none (hold) | none |

## Notes

- **Garmin Personal ≠ Garmin business.** The Personal column describes the owner's private experiment. It is
  never evidence for HC-SDK-001.
- **Google filter fields** for exercise, distance, heart rate, resting HR and VO2 max follow Google's documented
  patterns and are marked INFERRED in the requests. Confirm them against the discovery document.
- **WHOOP and Polar** are fully public references, but their templates stay gated until rights are recorded.
- **D items are excluded on purpose:** writes (revocation, deregistration, user registration, webhook
  management), an unapproved scope, or project-level setup. They belong to the private service after approval.
