# Provider registration walkthrough (Postman edition)

Owner instructions for registering every outstanding provider and testing it with the Postman package. Facts were
checked against official public pages on 2026-12-24. Portals change, so confirm each step on the provider's site.
Where a fact could not be confirmed publicly, it is marked **UNVERIFIED**.

> **Account creation, credentials and successful Postman requests never activate an SDK feature.** Each
> section ends with the conditions that must hold first. All of them also require the
> [activation checklist](../provider-activation-checklist.md).

**Common preparation (once).** Do this before any provider:

- a company-controlled email with MFA;
- legal entity details for Koras Technologies LLC (with a D-U-N-S number where asked);
- a real website, privacy policy and terms;
- an owned HTTPS callback host for the private service.

For **Postman testing**, register the matching Postman callback as an *additional* redirect URI on development
clients, and remove it before production. Postman has two, and the registered URI must match exactly:

| Callback | When Postman uses it | Used here for |
|---|---|---|
| `https://oauth.pstmn.io/v1/browser-callback` | **Authorize using browser** is on | Google Health |
| `https://oauth.pstmn.io/v1/callback` | **Authorize using browser** is off | WHOOP and Polar, as registered by the owner |

Both belong to Postman. Neither meets the activation requirement for an owned HTTPS callback host.

Describe the use truthfully:
an independent open-source SDK plus the private KORAS Health Connect service, read-only, and any analytics or
AI/MCP use. Never present estimated users as current users.

**Recommended order.** This follows the onboarding README.

1. FIT question (with Garmin).
2. Garmin business.
3. Google Health (already in Testing).
4. COROS.
5. Suunto.
6. WHOOP.
7. Polar.
8. Apple HealthKit.
9. Android Health Connect.
10. Samsung Health.

Strava and Oura stay on hold throughout.

---

## 1. Google Health API (HC-SDK-005): development client exists

**Owner state:**

- an OAuth development client: External audience, Testing mode, read-only scopes;
- 6/6 initial connectivity tests passed (owner report).

**Links:**

- [Setup](https://developers.google.com/health/setup)
- [Scopes](https://developers.google.com/health/scopes)
- [Data types](https://developers.google.com/health/data-types)
- [REST reference](https://developers.google.com/health/reference/rest)
- [App verification](https://developers.google.com/health/app-verification)
- [Rate limits](https://developers.google.com/health/rate-limits)
- [Google OAuth 2.0](https://developers.google.com/identity/protocols/oauth2)

**Account requirements:**

- an organization-controlled Google account administers the Cloud project;
- the *test users* must be **personal** Google Accounts (Workspace accounts are not supported as end users);
- the user type must be External (Internal is not supported).

**App registration fields (Google Auth Platform):**

- Branding: app name, support email, logo (optional), home page, privacy policy, terms, authorized domains;
- Audience: External, Testing, test users;
- Data Access: the scopes below;
- Clients: a **Web application** client with its authorized redirect URIs.

**OAuth callback:** add `https://oauth.pstmn.io/v1/browser-callback` to the development client's authorized
redirect URIs. Keep the production callback on a separate client.

**Credentials to obtain:**

- client ID → vault `google-health-client-id`;
- client secret → vault `google-health-client-secret`.

Delete any downloaded client JSON file after copying.

**Scopes (exactly these four):**

- `https://www.googleapis.com/auth/googlehealth.profile.readonly`
- `https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly`
- `https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly`
- `https://www.googleapis.com/auth/googlehealth.sleep.readonly`

Device information (`pairedDevices`) needs `googlehealth.settings.readonly`, which is not approved. Do not add it
without a recorded decision.

**Partner or commercial approval:**

- Testing mode: at most 100 users, and refresh tokens **expire after 7 days**.
- Most Google Health scopes are **restricted**. Production needs OAuth app verification plus an **annual CASA
  security assessment**. Google cites tier 2 at about 2–3 weeks and tier 3 at about 4–6 weeks, with fees in the
  US$500–4,500 range. Confirm current figures.
- In-app health-data disclosures and compliance with the Google Health API user-data policy are also required.
- Per-scope sensitive or restricted classification: **UNVERIFIED** (Google only states that "most" scopes are
  restricted).

**Postman:** collection **KORAS Google Health Development**.

1. Authorization tab > **Get New Access Token**.
2. Run folder 01 (expect 401).
3. Run folders 05, 06 and 08–14 (data).
4. Run folder 16 (calories roll-up), 17 (pagination), 18 (empty window), 19 (historical and reconciliation) and
   21 (errors).
5. Use 03/04 only when testing the refresh and revoke lifecycle.

**Discrepancy to reconcile:** Google's v4beta reference states that the legacy Fitbit Web API was turned off on
**2026-10-30**. The compliance matrix records **2026-11-02**. Re-check and correct the matrix in a separate
documentation change.

**Before activating HC-SDK-005:**

- OAuth verification and CASA status recorded;
- user-data policy reviewed;
- data model mapped to the SDK contracts (filter fields marked INFERRED in the collection confirmed);
- an APPROVED `SourcePolicy` with an evidence reference;
- the activation checklist passed.

## 2. Garmin Connect Developer Program, business (HC-SDK-001), with the FIT question (HC-SDK-012)

**Links:**

- [Program overview](https://developer.garmin.com/gc-developer-program/overview/)
- [Health API](https://developer.garmin.com/gc-developer-program/enterprise/health-api/)
- [OAuth2.0 PKCE specification (PDF)](https://developerportal.garmin.com/sites/default/files/OAuth2PKCE.pdf)

**Account requirements:**

- a company-controlled Garmin account;
- legal entity details, a real website and privacy policy.

**Registration:** **Request Now** for the business program. Name only the Health API and Activity API you need.
Describe the public SDK and the private service separately. In the same application, ask about:

- SDK redistribution;
- FIT parsing and redistribution of an independent FIT decoder (**SDK-D11**);
- permitted data categories and retention;
- AI/MCP use.

**OAuth (from Garmin's public PKCE specification):**

- authorize at `https://connect.garmin.com/oauth2Confirm` (S256);
- token at `https://connectapi.garmin.com/di-oauth2-service/oauth/token`;
- access tokens last 86,400 s; refresh tokens about 90 days.

**Callback:** your owned HTTPS host, plus the Postman callback for development if Garmin allows it.

**Credentials (after approval):**

- `garmin-business-client-id` and `garmin-business-client-secret`.

**Scopes:** permissions are granted per user, for example HEALTH_EXPORT and ACTIVITY_EXPORT.

**Commercial approval:**

- a business review;
- Starter access is limited;
- Enterprise access is needed for historical backfill and larger capacity.

Summary and backfill endpoints are documented only in the partner portal. They are not templated until the
issued reference is available.

**Postman:** Onboarding collection > *Garmin Connect Developer Program (HC-SDK-001) gated*. It contains User ID
and User permissions. Set `garmin_business_activation_approval_ref` only after approval.

**The Garmin Personal API never substitutes for this.**

**Before activating:**

- written authorization for this architecture (Developer Program Agreement §5.2(o)(q)(t) considered);
- FIT answer recorded if FIT files are delivered;
- field reference received;
- the activation checklist passed.

## 3. Garmin Connect Personal API (private, noncommercial; not an SDK feature)

**Owner state:** 9/9 initial tests passed (owner report).

**Links:**

- [Personal API](https://developer.garmin.com/gc-developer-program/personal/personal-api)
- [FAQ](https://developer.garmin.com/gc-developer-program/personal/personal-faq/)

**Key:** Garmin Connect (web) > Settings > Personal API Key > Create Key.

- Accept the terms and choose an expiry: 30, 90 or 180 days, or 1 year.
- The key is shown **once**. Store it as `garmin-personal-api-key`.

**Token:** the key is exchanged for a bearer token valid for at most **24 h** (no refresh token).

**Revocation:** delete the key on the same page.

**Terms:**

- Garmin's Terms of Use prohibit commercial use of the Personal API;
- it is not for applications serving multiple users;
- Supplemental Terms for Personal API Access apply.

**Postman:** the **PRIVATE** collection only. Keep it out of the public repository.

**Never:**

- use it to validate, unblock or support HC-SDK-001;
- download or decode FIT files with it.

## 4. COROS (HC-SDK-009): documentation only

**Links:**

- [Submit an API Application](https://support.coros.com/hc/en-us/articles/17085887816340-Submit-an-API-Application)
- [Partner API](https://support.coros.com/hc/en-us/articles/53181766856724)

The articles could not be fetched automatically; read them in a browser.

**Account requirements:** a registered company, an established platform, an authorized technical contact, and
security and privacy practices. A pre-launch company may not qualify, so state your actual maturity.

**Registration:** submit the form and email **api@coros.com** as the article instructs.

**Callback:** your owned HTTPS host.

**Credentials:** a partner-issued client ID and secret, only if approved (`coros-client-id`,
`coros-client-secret`).

**Scopes:** as COROS approves.

**Approval:**

- the partner assessment;
- the non-public API terms;
- endpoint documentation, which is shared only after approval.

COROS MCP is not a substitute.

**Postman:** no requests. Add templates only from the issued reference, after approval.

**Before activating:** partner approval and terms recorded, and the activation checklist passed.

## 5. Suunto (HC-SDK-011): gated

**Links:**

- [API Zone](https://apizone.suunto.com/)
- [How to start](https://apizone.suunto.com/how-to-start)
- [FAQ](https://apizone.suunto.com/faq)

**Account requirements:** company only. Apply through the API Zone web form and accept the API agreement.

**App fields:** company, application, website, technical contact, data use and privacy.

**OAuth:**

- authorize at `https://cloudapi-oauth.suunto.com/oauth/authorize`;
- token at `https://cloudapi-oauth.suunto.com/oauth/token`;
- API host `https://cloudapi.suunto.com`.

**Callback:** set it in the subscription's OAuth settings.

**Credentials:**

- `suunto-client-id`, `suunto-client-secret`;
- `suunto-subscription-key-primary`, plus the secondary key for rotation.

**Approval:**

- partner acceptance;
- the Development API product (all endpoints, lower limits);
- production access is a separate request.

The full endpoint reference is behind the sign-in (**UNVERIFIED** publicly), so only `/v2/workouts` is templated.

**Postman:** Onboarding collection > *Suunto (HC-SDK-011) gated* > *Workouts*.

**Before activating:**

- partner terms recorded;
- production approval granted separately;
- the activation checklist passed.

## 6. WHOOP (HC-SDK-006): gated

**Links:**

- [Developer docs](https://developer.whoop.com/docs/developing/overview)
- [OAuth](https://developer.whoop.com/docs/developing/oauth)
- [API reference](https://developer.whoop.com/api)
- [Webhooks](https://developer.whoop.com/docs/developing/webhooks)
- [Rate limits](https://developer.whoop.com/docs/developing/rate-limiting)
- [Terms](https://developer.whoop.com/api-terms-of-use/)
- [Dashboard](https://developer-dashboard.whoop.com)

**Account requirements:** a WHOOP account with the membership the developer program requires.

**App fields:** name, organization, website, description of the use case, redirect URIs, scopes.

**Callback:** `https://oauth.pstmn.io/v1/callback` for development, with **Authorize using browser** off.

**Credentials:** `whoop-client-id`, `whoop-client-secret`.

**Scopes:** `read:profile read:body_measurement read:cycles read:recovery read:sleep read:workout offline`.
The owner's app lists the six `read:` scopes; `offline` is requested in addition and yields a refresh token. Remove it
from `whoop_scopes` if WHOOP refuses it. Each refresh invalidates the previous access and refresh tokens.

**Approval:**

- the launch or app review before distribution;
- terms constraints: §4.2(3) no use for creating, testing, training or improving any AI or ML system, §4.2(2) no permanent copies beyond cache headers, §3.1(16) no
  competing, §5.2 public statements;
- rate limits: 100 requests/min and 10,000/day.

**Postman:** Onboarding collection > *WHOOP (HC-SDK-006) gated*. It covers the profile, body, cycles, recovery,
sleep and workouts requests, plus pagination.

**Before activating:**

- written clearance for SDK redistribution, SaaS use, analytics, retention and AI/MCP;
- the activation checklist passed.

## 7. Polar AccessLink v3 (HC-SDK-008): gated

**Links:**

- [AccessLink v3 reference](https://www.polar.com/accesslink-api/)
- [Admin portal](https://admin.polaraccesslink.com/)
- [Polar API agreement](https://www.polar.com/en/legal/polar-api-agreement)

**Account requirements:** a Polar Flow account for an authorized development contact, with a verified email.

**App fields:** application name, organization, website, redirect URL, description.

**OAuth:**

- authorize at `https://flow.polar.com/oauth2/authorization`;
- token at `https://polarremote.com/v2/oauth2/token` (HTTP Basic client authentication);
- scope `accesslink.read_all`.

**Credentials:** `polar-client-id`, `polar-client-secret`.

**After consent:** register the user once with `POST /v3/users`, a write. This is deliberately **not** in the
collection; do it by hand only after approval.

**Approval:**

- ask Polar business support about commercial and open-source SDK use;
- licence §2.2 (no competing or re-licensing);
- §3.3: delete tokens on member request (tokens do not expire).

The public page is titled v3. A v4 API was referenced earlier but **no v4 reference was found**, so confirm the
version for your client.

**Postman:** Onboarding collection > *Polar AccessLink v3 (HC-SDK-008) gated*. It covers exercises, daily
activity, continuous heart rate, sleep, Nightly Recharge, cardio load and physical info.

**Before activating:**

- distribution rights recorded;
- version confirmed;
- the activation checklist passed.

## 8. Apple HealthKit (HC-SDK-003): native device testing, no Postman request

**Links:**

- [Setting up HealthKit](https://developer.apple.com/documentation/healthkit/setting-up-healthkit)
- [Authorizing access](https://developer.apple.com/documentation/healthkit/authorizing-access-to-health-data)
- [HealthKit entitlement](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.healthkit)

**Account requirements:** Apple Developer Program membership for Koras Technologies LLC (D-U-N-S; Apple lists
US$99/year), a Mac with Xcode, and a physical iPhone with synthetic or test Health data.

**Registration:**

- your team and bundle ID;
- the HealthKit capability;
- `NSHealthShareUsageDescription` (the app exits without it). Add `NSHealthUpdateUsageDescription` only if
  writing is approved.

**Credentials:** a signing identity and provisioning profiles. These stay private and never go into Postman.

**Testing:**

- run the test app as described in the [native guide](../../../../mobile/README.md#ios-test-app);
- request per-type read authorization;
- test granted, partial, denied and revoked states;
- verify envelopes with `NativeHandoffReceiver`.

**Before activating:** a device-test record, an APPROVED `apple_healthkit` policy, and the checklist passed.

## 9. Android Health Connect (HC-SDK-004): native device testing, no Postman request

**Links:**

- [Get started](https://developer.android.com/health-and-fitness/guides/health-connect/develop/get-started)
- [Declare access](https://developer.android.com/health-and-fitness/guides/health-connect/publish/declare-access)
- [Health apps declaration](https://support.google.com/googleplay/android-developer/answer/14738291)

**Account requirements:** Android Studio, a physical device (Health Connect is built in from Android 14), and a
Play Console organization account (Google lists a US$25 one-time fee).

**Registration:**

- manifest `android.permission.health.READ_*` permissions;
- a rationale activity for `androidx.health.ACTION_SHOW_PERMISSIONS_RATIONALE`;
- the `VIEW_PERMISSION_USAGE` alias for Android 14 and later;
- the Play Console health apps declaration, matching the manifest.

**Credentials:** a signing keystore, kept private.

**Testing:**

- run the test app as described in the [native guide](../../../../mobile/README.md#android-test-app);
- the `PermissionController` request contract;
- grant, partial and revoke;
- the 30-day history limit without `READ_HEALTH_DATA_HISTORY`;
- change-token expiry → resync.

**Before activating:** a device-test record, the Play declaration recorded, an APPROVED policy, and the checklist
passed.

## 10. Samsung Health Data SDK (HC-SDK-010): native device testing, no Postman request

**Links:**

- [Process](https://developer.samsung.com/health/data/process.html)
- [Developer mode](https://developer.samsung.com/health/data/guide/developer-mode.html)
- [Permission request](https://developer.samsung.com/health/data/guide/hello-sdk/permission-request.html)
- [FAQ](https://developer.samsung.com/health/data/faq.html)
- [Partner request](https://developer.samsung.com/SHealth/business-partner/m48wvqi1mt9w2w4c)

**Account requirements:** a Samsung Account and a physical Galaxy device (no emulator).

**Registration:**

- **developer mode** for read-only testing. It is not partner approval;
- partner registration with the package name and release SHA-256 fingerprint;
- **never** request the write-access code;
- confirm the SDK licence before any binary enters a repository.

**Setup:** see the [native guide](../../../../mobile/README.md#samsung-health).

**Testing:** `HealthDataStore.getGrantedPermissions()` and `requestPermissions()`, plus grant, partial and revoke.

**Before activating:** partner approval, the licence position recorded, a device-test record, and the checklist
passed.

## 11. Strava (HC-SDK-002): POLICY HOLD, documentation only

**Links:**

- [API agreement](https://www.strava.com/legal/api)
- [API policy](https://www.strava.com/legal/api_policy)
- [Authentication](https://developers.strava.com/docs/authentication/)

**Do now:** policy and legal review only.

**Do not:**

- create an app at strava.com/settings/api;
- create a token or vault secret;
- add a Postman request;
- use the Strava MCP connector, an aggregator or an export.

API Policy §5.3 bars any AI use, including context-window ingestion. §5.4 bars combining data.

**Lifted only by:** a recorded legitimate resolution plus a separately reviewed code change.

## 12. Oura (HC-SDK-007): POLICY HOLD, documentation only

**Links:**

- [API and MCP agreement](https://cloud.ouraring.com/legal/api-agreement)
- [Authentication](https://cloud.ouraring.com/docs/authentication)

**Do now:** policy and legal review only.

**Do not:**

- create an application or token (personal access tokens are deprecated anyway);
- add a Postman request;
- use Oura's MCP as a workaround.

§2(c), §4 and §6(g) restrict AI relay and training. §5(f) requires 72 h deletion.

## 13. FIT import (HC-SDK-012): licensing dependency

**Links:** the
[FIT Protocol License](https://thisisant.developer.garmin.com/pages/developer/ant/licensing/flexible-and-interoperable-data-transfer-fit-protocol-license/index.html)
and the [FIT licensing review](../../../implementation/fit-licensing.md).

**Action:** ask Garmin in writing (with the business application, step 2) whether an independent Apache-2.0 FIT
decoder may be publicly redistributed. There is no portal, credential or Postman request. The local FIT
implementation stays on the unpushed local branch.

**Before activating:** a written licence position recorded, `file.fit` APPROVED_OFFLINE with evidence, and the
checklist passed.

---

## Recording an approval reference (gated providers)

When a provider grants the rights in its *Before activating* list, record the approval privately and give it a
reference. Then set `<provider>_activation_approval_ref` = `APPROVAL-<reference>` as a **current value** in the
KORAS Private Development environment. The gate only stops accidental sends. It is not evidence, and setting it
does not change any SDK status.
