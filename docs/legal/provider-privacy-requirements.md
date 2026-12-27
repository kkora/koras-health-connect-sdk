# Provider privacy requirements

> **Engineering due diligence, not legal review (2026-12-25).** This page summarizes privacy-relevant
> obligations from public provider terms, as reviewed in the
> [provider compliance matrix](../implementation/provider-compliance-matrix.md) and updated on 2026-12-25.
> "Not addressed" means the public terms say nothing on the point. "Not public" means the terms are behind a
> sign-in or partner agreement. Re-check every row before any activation and at least every 90 days.
> Nothing here grants, implies or replaces a provider approval, and completing the privacy policy does not
> activate any integration.

## Summary

| Provider | Feature | SDK status | Privacy policy required | AI / ML restriction | Deletion / retention | Breach notice |
|---|---|---|---|---|---|---|
| Garmin | HC-SDK-001 | BLOCKED_EXTERNAL_PERMISSION | **Yes**: conspicuous notice and consent (§5.3, §15.4) | AI transparency statement and explicit, withdrawable consent before any AI processing (§15.10) | Honour erasure requests (§15.4(d)); destroy copies on termination (§9.5) | **24 hours** for a confirmed breach (§5.1(g)–(h)) |
| Google Health API | HC-SDK-005 | BLOCKED_EXTERNAL_PERMISSION | **Yes**: dedicated HTML page, ideally on a verified domain linked from the home page, plus in-app disclosure | No explicit AI clause found; Limited Use and derived-data rules bind | Honour deletion requests; no timeframe stated | Report breaches to Google |
| WHOOP | HC-SDK-006 | BLOCKED_EXTERNAL_PERMISSION | **Yes** (§2); URL checked at tier review | **No AI/ML development or training** (§4) | No permanent copies; cache headers; delete on termination (§4, §7) | **48 hours** to WHOOP (§2) |
| Polar | HC-SDK-008 | BLOCKED_EXTERNAL_PERMISSION | **Yes** (§3.1.4) | Not addressed | Delete tokens when access ends (§3.3); delete all data on termination (§8.4) | Not addressed |
| COROS | HC-SDK-009 | BLOCKED_EXTERNAL_PERMISSION | Not public ("standard security and data privacy compliance" required) | Not public | Not public | Not public |
| Suunto | HC-SDK-011 | BLOCKED_EXTERNAL_PERMISSION | Not public | Not public | Not public | Not public |
| Apple HealthKit | HC-SDK-003 | BLOCKED_EXTERNAL_PERMISSION | **Yes**, in App Store Connect and in the app (5.1.1(i)) | Explicit permission before sharing with third-party AI (5.1.2(i)) | Policy must explain retention, revocation and deletion; no health data in iCloud (5.1.3(ii)) | Not addressed |
| Android Health Connect | HC-SDK-004 | BLOCKED_EXTERNAL_PERMISSION | **Yes**, in the app, the Play listing and a rationale activity | Not addressed; all uses beyond the approved use case prohibited | Disclose user deletion controls | Not addressed |
| Samsung Health | HC-SDK-010 | BLOCKED_ENVIRONMENT | Not found | Not found | Not found | Not found |
| Strava | HC-SDK-002 | **POLICY_HOLD** | Yes, GDPR-grade (§7.3) | **Any AI use barred** (§5.3) | 7-day cache; deletions within 48 h; delete within 30 days of revocation | 24 hours (§8.3) |
| Oura | HC-SDK-007 | **POLICY_HOLD** | Yes, conspicuous (§5(c)) | **AI training and AI relay barred** (§2(c), §4, §6(g)) | 72 h deletion (§5(f)) | 24 hours (§9(b)) |

## Common requirements applied to every provider

The Dev application applies the strictest rule found across providers to all of them:

- explicit user authorization before any access, with minimum read-only scopes;
- a privacy policy that accurately describes collection, use and sharing;
- user access to their data on request and an easy-to-find support contact;
- encryption in transit (HTTPS) and at rest;
- no sale, licensing, advertising use, brokering or redistribution of data, even with user consent;
- no AI or ML use of any kind (training, fine-tuning, evaluation, inference or context ingestion);
- no permanent copies; delete at the end of a test, on revocation and on request;
- revoke tokens when a user disconnects;
- notify a provider of a security incident within the shortest provider deadline (**24 hours**: Garmin, Strava
  and Oura; WHOOP 48 hours);
- no credentials embedded in open-source code; each operator registers its own application;
- no medical-device use, diagnosis or medical advice.

## Garmin (Connect Developer Program)

- **Access:** partner programme; business application and evaluation environment. Personal API keys are for
  personal noncommercial use and are not used to validate the commercial integration.
- **Terms reviewed:** Developer Program Agreement (FRM-0952 Rev. B) §5.2(o)(q): no making the API available to
  third parties, no combining or integrating without authorization; §5.2(t): no competing.
- **Privacy (agreement text, metadata dated 2026-03-03):**
  - §5.3, §15.4: the licensee posts its own privacy notices, gives conspicuous notice under applicable data
    protection laws before collecting personal data, obtains consent and lets users withdraw it easily;
  - §15.4(b)–(d): process data only as notified and consented; honour access, rectification, erasure and
    export requests;
  - §15.5: no sale of personal data received through the API without the user's lawful consent; §5.2(e): no
    deriving income from the API without Garmin's written permission;
  - §15.8: never collect Garmin credentials;
  - §15.10: an **AI transparency statement** and explicit, withdrawable consent before any AI processing or
    training. The Dev application does no AI processing, so no statement is needed today;
  - §5.1(f)–(h): a security programme meeting Garmin's minimum security requirements; notify Garmin within
    **24 hours** of a confirmed breach or discovered security weakness.
- **Unverified:** a "Delete User Registration" call when a user disconnects (OAuth2 PKCE document, not
  readable); Personal API supplemental terms (behind sign-in). Review at application time (checklist G-10).
- **FIT:** FIT decoding stays excluded pending Garmin's written clarification (HC-SDK-012).

## Google Health API

- **Access:** Google OAuth with restricted health scopes; Testing mode in development (refresh tokens expire
  after 7 days; unverified apps are capped in users). Production needs OAuth app verification and an annual
  CASA security assessment for restricted scopes.
- **Policies:** Google API Services User Data Policy, including the **Limited Use** requirements, and the
  Google Health API developer user data policy.
- **Policy dates:** Google Health API Developer and User Data Policy and Developer Terms, effective
  2026-03-24; Google API Services User Data Policy, last updated 2024-02-15.
- **Privacy policy:** required for every app; must explain what happens to data when an account is
  deactivated or deleted, and must state that use follows the policy, including the Limited Use
  requirements. For OAuth verification it must be a dedicated HTML page, preferably on the app's home-page
  domain or a verified domain, linked from the home page and listed in the OAuth client configuration. A
  GitHub URL may not satisfy verification (checklist G-01). In-app disclosure cannot live only in the policy.
- **Consent:** no collection before affirmative user consent.
- **Security:** encrypt user data, including OAuth access and refresh tokens, at rest; periodic security
  assessment (CASA) if data leaves the device; report breaches to Google.
- **Approval:** all Google Health API scopes are restricted; unverified clients are capped at 100 users.
- **Limited Use:** use data only to provide user-facing features; no transfer except as needed for those
  features, for security, for legal compliance or in a merger with notice; no advertising use; no human
  reading except with consent, for security, for legal compliance or for internal operations on aggregated
  data; no sale.
- **AI/ML:** no explicit AI or model-training clause was found in the Google Health API policy or terms
  (2026-12-25). The Limited Use and derived-data rules remain binding. The Dev application does not use data
  for AI at all.
- **Scopes in use:** read-only only; device information needs a scope that is not approved and is not
  requested.

## WHOOP

Source: WHOOP API Terms of Use, effective 6 October 2026, and WHOOP developer documentation (reviewed
2026-12-25).

| Topic | Requirement | Section |
|---|---|---|
| Consent | Each end user must expressly authorize the app before any data access; the developer warrants it has all consents required by law | §2 |
| Third-party exposure | No exposure to other users or third parties without explicit opt-in consent | §4 |
| Privacy policy | Provide and adhere to a privacy policy that clearly and accurately describes what is collected and how it is used and shared; comply with data privacy laws. The Privacy Policy URL must be accurate in the Developer Dashboard before a tier request | §2; App Approval |
| User access | Let users access the data collected about them on request; provide easily accessible support contact information | §2 |
| Encryption | WHOOP data encrypted in transit and at rest, over a secure channel such as HTTPS; developer fully responsible for security | §2 |
| Retention | No databases or permanent copies; no cached copies longer than the cache header permits | §4 |
| Deletion | On termination or discontinued access: stop using the APIs and delete cached or stored content immediately. On user disconnect, revoke the token (`DELETE /v2/user/access`) | §7; OAuth docs |
| Explicit user deletion right | Not addressed beyond the above; the Dev application deletes on request anyway | — |
| Incident notification | Notify WHOOP within **48 hours** of discovering a security incident, at the security notification address in the terms; notify users where law requires or WHOOP reasonably requests; assist the investigation | §2 |
| Sale and advertising | No marketing, selling, licensing or leasing of data, **even if the user consents**; no use in advertisements without WHOOP's written consent | §2, §3 |
| Redistribution | No sublicensing, redistribution or syndication of API access; no competing product; no reverse engineering | §3 |
| Confidentiality | API materials are confidential; **developer credentials may not be embedded in open-source projects**; credentials not shared or reused across applications | §1, §3 |
| AI / ML | No use of the API or WHOOP data to create, develop, test, train, fine-tune or improve any large language model or other ML or AI model, application or system | §4 |
| Medical | No medical device use and no medical or professional advice | §3 |
| Publicity | No statement referencing WHOOP or its APIs without WHOOP's prior written approval; stating that an app uses WHOOP APIs to relevant third parties is permitted | §5 (checklist G-09) |
| Approval and limits | New apps start on a Sandbox tier of 10 connected members; higher tiers need manual approval; serving more users than allowed needs written consent | §1; App Approval |
| Minors | Not addressed | — |
| Changes | Terms change on notice; at least ten days' notice for material changes where practicable | §9 |

**Activation status:** unchanged. WHOOP stays BLOCKED_EXTERNAL_PERMISSION, with AI egress denied, until the
owner's terms review and the activation checklist are complete. A published privacy policy is necessary but
not sufficient.

## Polar (AccessLink)

- **Terms reviewed:** Polar Limited License (2025-08-22) §2.2: no competing or re-licensing; §3.3: delete
  tokens on member request. Tokens do not expire; a 30-day exercise window applies.
- §3.1.1: use data only under the member's explicit authorization; no distribution to external sources
  without explicit permission. §3.1.4: a privacy policy that clearly discloses data handling. §3.1.6: tell
  users whether the app collects or stores data. §8.4: destroy all data on termination.
- AI/ML, security and breach-notification provisions: not addressed in the public agreement.
- **Write operation:** user registration (`POST /v3/users`) is a write and is done only manually after approval.

## COROS

- Partner API; eligibility requires an established platform and acceptance of non-public API terms.
- Privacy obligations: **not public**. Review at application time (G-10).

## Suunto

- Partner API through Suunto API Zone; company-only access; the agreement is visible only in the application
  form.
- Privacy obligations: **not public**. Review at application time (G-10).

## Apple HealthKit

- On-device framework; no Koras server receives HealthKit data in the current design. An app that adopts the
  SDK may send signed records to its own backend, and is responsible for disclosing that.
- App Store Review Guidelines (last updated 2026-10-16): 5.1.1 (privacy policy linked in App Store Connect
  and in the app, covering retention, deletion and consent withdrawal; consent with easy withdrawal; in-app
  account deletion), 5.1.2(i) (explicit permission before sharing with third parties, including third-party
  AI), 5.1.3 (no advertising or data-mining use of health data; no health data in iCloud).
- Developer Program License Agreement §3.3.3(H): use health data only to provide health and fitness services
  as expressly consented; never share or sell it to advertising platforms, data brokers or resellers.
- Requires an Apple Developer Program membership for Koras Technologies LLC and the HealthKit entitlement.

## Android Health Connect

- On-device Jetpack SDK. Google Play requires a health-apps declaration matching the declared permissions,
  a privacy policy accessible from the app and the Play listing (covering deletion on account closure), and a
  permission-rationale activity that displays the same policy.
- No sale, advertising, data-broker or credit use; third-party transfers only with explicit consent;
  encryption at rest and in transit; no apps that solely target children.
- 30 days of history before the first grant, unless the history permission is granted; background reads
  need a separate permission.

## Samsung Health

- On-device Samsung Health Data SDK. Without a partnership it works only in developer mode; partner approval
  is required for distribution. The SDK licence and redistribution terms are unverified; no binary is
  redistributed.
- Users must agree to the SDK data permissions. No public privacy-policy, AI or retention terms were found
  for the Data SDK; confirm in the partner process (G-10).

## Strava — POLICY_HOLD

- **Status: POLICY_HOLD (HC-SDK-002).** No account, app, credential or request.
- API Policy (effective 2026-06-01) §5.3 bars any AI use of Strava data, including context-window
  ingestion; §5.4 bars combining with other data; §6.2 7-day cache; §6.3 deletions reflected within 48 hours;
  §7.4 delete within 30 days of revocation; §8.3 breach notice within 24 hours; §5.10 no sale even with consent.
- The privacy policy does not lift the hold.

## Oura — POLICY_HOLD

- **Status: POLICY_HOLD (HC-SDK-007).** No account, app, credential or request.
- API Agreement (effective 2026-06-08) §4 and §6(g) bar AI training; §2(c) bars aggregators relaying data to
  AI; §5(f) 72-hour deletion; §9(b) incident notice within 24 hours; §4(a)(ix) no competing.
- The privacy policy does not lift the hold.

## Sources (retrieved 2026-12-25; each returned HTTP 200 on that date)

| Provider | Official source |
|---|---|
| Garmin | [Developer Program overview](https://developer.garmin.com/gc-developer-program/overview/) · [Developer Program Agreement (PDF)](https://www8.garmin.com/en-US/GARMINCONNECTDEVELOPERPROGRAMAGREEMENT/GARMINCONNECTDEVELOPERPROGRAMAGREEMENT_EN.pdf) |
| Google Health API | [Developer and User Data Policy](https://developers.google.com/health/policies/health-api-developer-user-data-policy) · [Developer Terms](https://developers.google.com/health/policies/health-api-developer-terms-and-conditions) · [API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy) · [OAuth privacy policy requirements](https://support.google.com/cloud/answer/13806988) |
| WHOOP | [API Terms of Use](https://developer.whoop.com/api-terms-of-use/) · [App approval](https://developer.whoop.com/docs/developing/app-approval) · [OAuth](https://developer.whoop.com/docs/developing/oauth) |
| Polar | [Polar API Agreement](https://www.polar.com/en/legal/polar-api-agreement) |
| COROS | [Submit an API application](https://support.coros.com/hc/en-us/articles/17085887816340-Submit-an-API-Application) |
| Suunto | [API Zone FAQ](https://apizone.suunto.com/faq) |
| Apple HealthKit | [App Review Guidelines](https://developer.apple.com/app-store/review/guidelines/) · [Developer Program License Agreement](https://developer.apple.com/support/terms/apple-developer-program-license-agreement/) |
| Android Health Connect | [Google Play User Data policy](https://support.google.com/googleplay/android-developer/answer/9888170) |
| Samsung Health | [Data SDK process](https://developer.samsung.com/health/data/process.html) |
| Strava | [API Agreement](https://www.strava.com/legal/api) · [API Policy](https://www.strava.com/legal/api_policy) |
| Oura | [API and MCP Agreement](https://cloud.ouraring.com/legal/api-agreement) |

Not retrieved: COROS API Terms (not public), the Suunto API agreement (shown only in the application form),
the Samsung Data SDK licence, Garmin Personal API supplemental terms (behind sign-in) and the deletion
section of Garmin's OAuth2 PKCE document.
