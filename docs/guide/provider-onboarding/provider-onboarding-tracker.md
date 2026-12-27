# Provider onboarding tracker

Last updated: 2026-12-25 (native bridges tested without devices; WHOOP, Polar, COROS and Suunto progress recorded).

There are two separate status columns:

- **SDK status** comes from the generated [feature register](../../implementation/feature-register.md), which is
  built from executed tests. This tracker never edits it.
- **Onboarding status** records owner progress outside the codebase.

A feature's SDK status changes only after it passes the
[activation checklist](provider-activation-checklist.md) and the register is regenerated.

## Onboarding status vocabulary

| Status | Meaning |
|---|---|
| NOT_STARTED | No owner action yet |
| PREPARING | Prerequisites being assembled (company identity, policies, callback host, devices) |
| APPLIED | Application or registration submitted; reference recorded |
| UNDER_REVIEW | Provider is assessing; no access granted |
| DEV_ACCESS_GRANTED | Development access or credentials issued; stored in the private vault |
| RIGHTS_VERIFIED | Use, distribution, data-category and AI/MCP rights for this architecture confirmed in writing |
| READY_FOR_IMPLEMENTATION | Rights verified, API version and scopes mapped, technical prerequisites met; implementation may start |
| REJECTED / NOT_ELIGIBLE | Provider declined, or eligibility not met; feature stays blocked |
| ON_HOLD | Policy hold. Only policy and legal review is allowed. |
| DECISION_PENDING | Waiting for an owner decision, with no provider portal involved (FIT) |

Account creation or credentials alone never move a feature past DEV_ACCESS_GRANTED.

## Summary

| Feature | Integration | SDK status (register) | Onboarding status | Blocking item | PDF page |
|---|---|---|---|---|---:|
| HC-SDK-001 | Garmin | BLOCKED_EXTERNAL_PERMISSION | NOT_STARTED | Business-program approval and written authorization; FIT question | 3 |
| HC-SDK-002 | Strava | **POLICY_HOLD** | ON_HOLD | API Policy §5.3 (no AI use) and §5.4 (no combining data) | 12 |
| HC-SDK-003 | Apple HealthKit | BLOCKED_EXTERNAL_PERMISSION | PREPARING | Approved source policy; Apple Developer Program enrolment; HealthKit entitlement; App Review | 9 |
| HC-SDK-004 | Android Health Connect | BLOCKED_EXTERNAL_PERMISSION | PREPARING | Approved source policy; Play health-apps declaration | 10 |
| HC-SDK-005 | Fitbit / Google Health API | BLOCKED_EXTERNAL_PERMISSION | DEV_ACCESS_GRANTED (Testing only) | OAuth verification and CASA for restricted scopes; migration to the Google Health API | 4 |
| HC-SDK-006 | WHOOP | BLOCKED_EXTERNAL_PERMISSION | DEV_ACCESS_GRANTED (Sandbox only) | Terms review (§4.2 AI and copies; §3.1(16) no competing); launch review | 5 |
| HC-SDK-007 | Oura | **POLICY_HOLD** | ON_HOLD | API Agreement AI-relay restrictions (§2(c), §4, §6(g)); 72 h deletion | 13 |
| HC-SDK-008 | Polar | BLOCKED_EXTERNAL_PERMISSION | DEV_ACCESS_GRANTED | Licence review (§2.1, §2.2); written rights for source distribution | 6 |
| HC-SDK-009 | COROS | BLOCKED_EXTERNAL_PERMISSION | APPLIED | Partner eligibility; non-public API terms | 7 |
| HC-SDK-010 | Samsung Health | BLOCKED_ENVIRONMENT | PREPARING | Data SDK licence; test on a Galaxy device; partner registration | 11 |
| HC-SDK-011 | Suunto | BLOCKED_EXTERNAL_PERMISSION | UNDER_REVIEW | Partner acceptance; development subscription | 8 |
| HC-SDK-012 | FIT import | BLOCKED_EXTERNAL_PERMISSION | PREPARING | Written clarification from Garmin on FIT redistribution (SDK-D11); decision to ask recorded | 3 |

## How to record progress

Add a dated line under the feature's **Log**. Use non-secret facts only:

- dates;
- case or ticket references;
- the application or client ID where that is safe;
- the approved scope names;
- vault *references*.

Never record secret values or quote confidential provider correspondence. Record the source of every claim.

---

## HC-SDK-001 Garmin

- **Owner actions and account prerequisites:**
  - a company-controlled Garmin account with MFA;
  - the legal entity details;
  - a genuine website, privacy policy and terms;
  - an owned HTTPS callback host.
- **Registration and approval:**
  - apply to the Garmin Connect Developer Program (business), naming only the Health and Activity APIs you need;
  - describe the public SDK and the private SaaS separately;
  - ask about SDK redistribution, FIT parsing and licensing, permitted data categories, retention and
    AI/MCP use.
  - A personal API key is not a substitute.
  - Starter access is limited; Enterprise access is needed for historical data or larger capacity.
- **Credentials and permissions:**
  - OAuth 2.0 client ID (non-secret metadata) and client secret (vault);
  - the minimal approved APIs and delivery modes (push or ping) as enabled by Garmin.
- **Technical dependencies:**
  - Garmin's field reference (not public), required before any mapping;
  - the delivery endpoint for push data, verified through the SDK's pluggable webhook verifier (HC-SDK-053);
  - the FIT decision (HC-SDK-012) if FIT activity files are delivered.
- **Implementation and testing:** a `CloudProviderSpec` and mapper from the approved field reference; contract
  suite (HC-SDK-092); denial, revocation and deletion tests; recorded synthetic fixtures based on the
  reference (no real user data); a live test only with an authorized test account.
- **Activation and acceptance:**
  - written authorization for this architecture recorded as `approval_evidence_ref`;
  - an APPROVED `SourcePolicy` with exact categories and purposes;
  - the provider listed in `enabled_live_providers`;
  - every item in the activation checklist passed.
- **Risks and blockers:**
  - Developer Program Agreement §5.2(o)(q): no making the API available to third parties, no combining
    without authorization;
  - §5.2(t): no competing;
  - business eligibility.
- **Log:**
  - 2026-12-25: Owner reports read-only exploration of their own data with a **personal** Garmin key. That key is not
    business access and gives no SDK or commercial rights. Status unchanged.

## HC-SDK-002 Strava (policy hold)

- **Owner actions and account prerequisites:** **policy review only**. Document the exact use case:
  - public SDK distribution;
  - private SaaS display, storage and disclosure;
  - analytics;
  - AI/MCP exclusions.

  Then obtain an owner and legal assessment and, where needed, written provider clarification.
- **Registration and approval:** none while the hold stands. Do not create a developer app to "prepare"; a
  developer subscription does not clear the hold.
- **Credentials and permissions:** none. Do not create or store any.
- **Technical dependencies:** none. Held in code: `strava` and every ID starting with it are refused in
  configuration, policy and the registry.
- **Implementation and testing:** none. The existing tests prove the hold.
- **Activation and acceptance:** the hold is lifted only by a recorded, legitimate resolution that covers the
  actual use. That is an owner decision, documented with the allowed functions, exclusions and approval
  reference. Lifting it also needs a code change that is reviewed on its own.
- **Risks and blockers:**
  - API Policy (eff. 2026-06-01) §5.3 bars any AI use, including ingestion into a context window;
  - §5.4 bars combining with other data;
  - §6.2/§6.3 limit caching and require timely deletion.
  - These conflict with any AI/MCP use of Strava data.
  - No personal tokens, aggregators, manual import or MCP workarounds.
- **Log:**
  - 2026-12-25: Terms reviewed again; recommendation is to keep the full hold
    ([policy review](../../implementation/strava-oura-policy-decision.md)). Owner decision outstanding.

## HC-SDK-003 Apple HealthKit

- **Owner actions and account prerequisites:**
  - enrol Koras Technologies LLC in the Apple Developer Program (legal entity, D-U-N-S number, authorized
    representative; Apple lists US$99/year, so confirm before paying);
  - a Mac with current Xcode;
  - a physical iPhone with test Health data that is not real personal data.
- **Registration and approval:** a team and bundle ID you control; the HealthKit capability;
  `NSHealthShareUsageDescription`, plus the update description only if writing is approved; App Store
  review rules for health data before release.
- **Credentials and permissions:** no API key. You need a signing identity and provisioning profiles (kept
  private) and per-type read authorization granted on the device.
- **Technical dependencies:** build `mobile/ios` ([native guide](../../../mobile/README.md)); the handoff key
  (32 bytes or more) provisioned by the private backend; a durable `HandoffReplayGuard` in the backend.
- **Implementation and testing:**
  - build and run on the device;
  - test granted, partial, denied and revoked permissions;
  - check that envelopes verify against `NativeHandoffReceiver`;
  - exercise the existing Python contract tests with envelopes produced on the device (synthetic data).
- **Activation and acceptance:**
  - a build and device-test record (device, OS, Xcode version, signing team);
  - an APPROVED `apple_healthkit` policy with evidence;
  - the activation checklist passed.
- **Risks and blockers:**
  - App Review 5.1.2(i): explicit consent before third-party AI disclosure;
  - 5.1.3: no data mining or iCloud storage of health data;
  - tested on one iPhone only, without an Apple Watch, and deletions only in the simulator (L-03).
- **Log:**
  - 2026-12-25: Mac and Xcode available; bridge compiled and tested in the simulator with synthetic data. A signed
    iPhone build needs an App ID in an Apple account, which is the owner's step. Company
    enrolment is pending. Onboarding status → PREPARING.
  - 2026-12-26: The owner installed the test app on an iPhone; signing, consent and the empty source list passed. The bridge
    now lets the user select sources and tracks changes. Reading real records and change tracking still have to pass there.
  - 2026-12-26, after PR #7: 18 of 20 manual [phone tests](../../implementation/iphone-device-test.md) passed, including real
    reads and change tracking; two were skipped because no Apple Watch was available. The missing device test no longer
    blocks this feature; the approvals do.

## HC-SDK-004 Android Health Connect

- **Owner actions and account prerequisites:**
  - Android Studio with the Android SDK, Kotlin and Gradle;
  - a physical device (Health Connect is built into Android 14 and later);
  - a Play Console organization account (verified company and D-U-N-S number; Google lists a US$25 one-time fee).
- **Registration and approval:** a controlled package name and signing configuration; the Play Console
  health-apps declaration matching the manifest permissions and privacy policy.
- **Credentials and permissions:** no API key. You need the signing keystore (kept private) and per-type
  `READ_*` permissions only; history, background or write permissions only if justified and approved.
- **Technical dependencies:** build `mobile/android` ([native guide](../../../mobile/README.md)); a permission-rationale activity; the
  handoff key and durable replay guard in the backend.
- **Implementation and testing:**
  - grant, partial, denied and revoked tests through the Health Connect permission controller;
  - change tracking: additions, deletions of delivered records only, and expiry (`change_token_expired` leads to a resync);
  - envelope verification against the receiver;
  - no real records as fixtures.
- **Activation and acceptance:**
  - a device-test record;
  - the Play declaration recorded;
  - an APPROVED `android_health_connect` policy;
  - the activation checklist passed.
- **Risks and blockers:**
  - without the history permission, data older than 30 days before the first grant is unavailable;
  - background reads need their own permission;
  - tested on one phone only, and deletions only on an emulator (L-03).
- **Log:**
  - 2026-12-25: Android toolchain available; bridge compiled and tested against Health Connect on an emulator with
    synthetic data. No physical device was connected. Onboarding status → PREPARING.
  - 2026-12-26: the owner tested permissions, default-deny, signing and revocation on a physical phone. Reading the
    phone's own records was added and still has to pass there ([record](../../implementation/android-device-test.md)).
  - 2026-12-26, later: the owner's nine manual tests of the updated app passed, including reading the phone's own steps.
    Change tracking was reworked and tested on an emulator. Its phone test is next.
  - 2026-12-26, evening: all 19 manual phone tests passed, including change tracking. Two reviews led to further fixes,
    tested on an emulator. The missing device test no longer blocks this feature; the approvals do.
  - 2026-12-26, after PR #6: the owner repeated tests 10 to 14, 18 and 19 with the updated app; all passed. No phone test
    is outstanding.

## HC-SDK-005 Fitbit / Google Health API

- **Owner actions and account prerequisites:**
  - an organization-controlled Google account;
  - a separate development Cloud project (for example `koras-health-connect-dev`);
  - verified branding, privacy policy and website.
- **Registration and approval:**
  - enable the Google Health API;
  - set the consent screen to External / Testing, with designated test users;
  - add the least-privilege read scopes;
  - create a Web application OAuth client with the real redirect URI;
  - complete OAuth verification and the security assessment (CASA) for restricted scopes before wider use.
  - The legacy Fitbit Web API was retired on 2026-11-02, so do not target it.
- **Credentials and permissions:** OAuth client ID (metadata) and client secret (vault; delete loose
  downloaded JSON files). No generic API key. End-user health consent requires a personal Google account.
- **Technical dependencies:** map the Google Health API data model to the SDK contracts (HC-SDK-005
  acceptance needs this reconciliation); there is no sandbox, so live calls only with authorized test users.
- **Implementation and testing:** `OAuthProviderConfig` and `CloudProviderSpec`; scope-escalation, refresh
  and revocation tests; mapper tests from documented schemas with synthetic data.
- **Activation and acceptance:**
  - verification and CASA status recorded;
  - terms and user-data policy reviewed;
  - an APPROVED `fitbit` (or renamed) policy;
  - the activation checklist passed.
- **Risks and blockers:**
  - restricted-scope verification and annual CASA;
  - the user cap during verification (unverified);
  - the user-data policy limits AI use.
- **Log:**
  - 2026-12-24: Owner reports a Google OAuth development client (External audience, Testing mode, read-only
    scopes) and 6/6 initial connectivity tests passed (OAuth, identity, historical exercise, steps, heart rate,
    sleep). Onboarding status → DEV_ACCESS_GRANTED (Testing only). SDK status unchanged:
    BLOCKED_EXTERNAL_PERMISSION until verification, CASA, policy review and contract mapping are recorded.

## HC-SDK-006 WHOOP

- **Owner actions and account prerequisites:** a WHOOP account with the membership the developer program
  requires; review the developer terms.
- **Registration and approval:** register a development app with the real website, use-case description
  (public SDK plus private SaaS) and exact redirect URI; follow the launch or approval review before
  distribution.
- **Credentials and permissions:** OAuth client ID and client secret (vault); only the necessary read scopes
  (for example workout, sleep and recovery, if approved), using the names shown in the dashboard.
- **Technical dependencies:** confirm the API version (v2) and the webhook signature scheme; compare with
  the adapter contracts and consent handling.
- **Implementation and testing:** spec and mapper from the public OpenAPI; webhook verification tests;
  cache-header retention handling; AI egress stays denied unless the terms permit it.
- **Activation and acceptance:**
  - written clearance for SDK redistribution, SaaS use, analytics, retention and AI/MCP;
  - launch review status;
  - the activation checklist passed.
- **Risks and blockers:**
  - Terms (eff. 2026-10-06) §4.2(3): no use to create, test, train or improve any AI or ML system;
  - §4.2(2): no permanent copies beyond the cache headers;
  - §3.1(16): no competing;
  - §5.2: public statements need approval.
- **Log:**
  - 2026-12-25: Owner reports a development app in Sandbox with read scopes, credentials issued and the Postman
    callback registered. No request reported. Onboarding
    status → DEV_ACCESS_GRANTED (Sandbox only). Rights for a public SDK are not verified, so the SDK status is unchanged.

## HC-SDK-007 Oura (policy hold)

- **Owner actions and account prerequisites:** **policy review only**. Define the use:
  - public SDK and private SaaS;
  - data categories, analytics, attribution, retention and consent;
  - any downstream AI/MCP use.

  Then obtain an owner and legal review and, where needed, provider clarification.
- **Registration and approval:** none while the hold stands. Membership or MCP access does not imply
  permission.
- **Credentials and permissions:** none. Do not create old personal access tokens.
- **Technical dependencies:** none. Held in code: `oura` and every ID starting with it are refused.
- **Implementation and testing:** none. The existing tests prove the hold.
- **Activation and acceptance:** only a recorded, legitimate resolution that covers the actual use. Any
  authorized AI processing must meet Oura's contractual conditions. Lifting the hold also needs a code
  change that is reviewed on its own.
- **Risks and blockers:**
  - API and MCP Agreement (eff. 2026-06-08) §4/§6(g): AI training bans;
  - §2(c): aggregators may not relay data to AI;
  - §5(f): 72 h deletion;
  - §4(a)(ix): no competing.
  - Do not use exports, personal tokens or Oura's MCP as workarounds.
- **Log:**
  - 2026-12-25: Terms reviewed again; recommendation is to keep the full hold
    ([policy review](../../implementation/strava-oura-policy-decision.md)). Owner decision outstanding.

## HC-SDK-008 Polar

- **Owner actions and account prerequisites:** a Polar account (authorized development contact, verified
  email); review the terms shown during AccessLink registration.
- **Registration and approval:**
  - register the API client in the AccessLink administration portal (name, organization, website, redirect
    URL, a truthful description of the read-only use);
  - ask Polar business support (contact listed in the official documentation) about commercial and
    open-source SDK use.
  - Self-service client creation does not grant distribution rights.
- **Credentials and permissions:** OAuth client ID and client secret (vault); any event-delivery verification
  secret (vault).
- **Technical dependencies:** decide AccessLink v3 or v4 for the registered client and do not mix them; user
  registration flow where the version requires it.
- **Implementation and testing:**
  - spec and mapper from the public swagger for the chosen version;
  - webhook verification;
  - token deletion on member request (§3.3; tokens do not expire);
  - revocation tests.
- **Activation and acceptance:** licence review (§2.2: no competing or re-licensing) and distribution rights
  recorded; version confirmed; the activation checklist passed.
- **Risks and blockers:** licence restrictions; the 30-day exercise window; API version divergence.
- **Log:**
  - 2026-12-25: Owner reports an AccessLink client with credentials issued and the Postman callback registered. No
    request reported. Onboarding status → DEV_ACCESS_GRANTED. Rights for a public SDK are not verified, so the SDK
    status is unchanged.

## HC-SDK-009 COROS

- **Owner actions and account prerequisites:** legal company information, an authorized technical contact, a
  real website, privacy policy, target audience and purpose. **State the company's actual maturity.** Do not
  present estimated users as current users.
- **Registration and approval:** submit the official API application and send the requested details to the
  COROS API team as published; wait for the partner assessment; ask about open-source adapter
  redistribution, AI use, permitted data and limits. Do not submit duplicate applications.
- **Credentials and permissions:** an issued OAuth client ID and client secret (vault) if approved. No
  self-service key exists.
- **Technical dependencies:** a field reference from COROS (not public); confirm the protocol before any code.
- **Implementation and testing:** spec and mapper only from the issued reference; contract suite; denial
  tests.
- **Activation and acceptance:** partner approval and the non-public API terms reviewed and recorded; the
  activation checklist passed.
- **Risks and blockers:** eligibility requires an established platform, and a pre-launch company may not
  qualify (record the response and stay blocked); the terms are not public. COROS MCP or personal connections
  are not substitutes.
- **Log:**
  - 2026-12-25: Owner reports the partner application submitted and approval pending. No credentials issued.
    Onboarding status → APPLIED.

## HC-SDK-010 Samsung Health

- **Owner actions and account prerequisites:** a Samsung Account; a supported physical Galaxy device with
  current Samsung Health (emulators are not supported); Android Studio with the documented JDK.
- **Registration and approval:**
  - download the Samsung Health Data SDK and **confirm its licence before any binary enters a public
    repository**;
  - turn on developer mode for read-only testing (developer only, not end-user release);
  - apply for partner registration (package name, release signing SHA-256 fingerprint, requested read data
    types).
  - Do not request the write-access code.
- **Credentials and permissions:** an app signing keystore (kept private); a partner reference; device-level
  read permissions.
- **Technical dependencies:** implement `SamsungHealthReader` in a private app ([native guide](../../../mobile/README.md)); Samsung's SDK library is a private
  dependency and is never redistributed here; the handoff key and replay guard in the backend.
- **Implementation and testing:** read-only device tests in developer mode; permission grant, partial and
  revoke tests; envelope verification; no real records.
- **Activation and acceptance:** partner approval and app verification recorded; SDK licence position
  recorded; device-test record; the activation checklist passed.
- **Risks and blockers:** developer mode is not partner approval; the SDK licence and redistribution terms
  are unverified; nothing has run against Samsung's SDK yet (L-03).
- **Log:**
  - 2026-12-25: The vendor-neutral interface is
    compiled and tested with a fake reader. The Data SDK has not been downloaded and its licence not reviewed.
    Onboarding status → PREPARING.

## HC-SDK-011 Suunto

- **Owner actions and account prerequisites:** accurate company, application, website, technical contact,
  data-use and privacy information; a company email for the invitation.
- **Registration and approval:** apply through Suunto API Zone for development access; complete the partner
  review and agreement; subscribe to the Development API product; request production later, after
  development evidence is accepted.
- **Credentials and permissions:** primary and secondary API subscription keys (vault, with a rotation
  plan); the OAuth client ID and client secret (vault); separate development and production entries.
- **Technical dependencies:** two-part authentication (subscription key header plus the user's OAuth token):
  confirm the exact headers, scopes and token lifecycle in the approved documentation.
- **Implementation and testing:** a spec with the subscription-key header injected from configuration, never
  hard-coded; mapper from the approved reference; tests for missing or rotated keys.
- **Activation and acceptance:** partner acceptance and terms recorded; production access requested and
  approved separately; the activation checklist passed.
- **Risks and blockers:** company-only access; the agreement is visible only in the application form
  (unverified); production is a separate gate.
- **Log:**
  - 2026-12-25: Owner reports the partnership application submitted and under review. No credentials issued. Onboarding status → UNDER_REVIEW.

## HC-SDK-012 FIT import (licensing blocked)

- **Owner actions and account prerequisites:** **decision recorded (2026-12-24):** ask Garmin for written
  clarification on whether an independent, Apache-2.0 FIT decoder may be publicly redistributed, for example
  in the HC-SDK-001 business application or through Garmin's developer contact. Involve counsel if the answer is
  conditional. Asking is not permission: FIT stays blocked until a written answer is recorded.
- **Registration and approval:** no portal. What is needed is written clarification or permission from
  Garmin, or an owner decision, recorded with counsel, that independent redistribution is permitted.
- **Credentials and permissions:** none.
- **Technical dependencies:** the full implementation exists **only on the local branch
  `local/fit-implementation`**, which must never be pushed while SDK-D11 is open. Restoring it means
  cherry-picking the FIT commits, re-enabling `file.fit` with an approval evidence reference, and replacing the
  refusal tests.
- **Implementation and testing:** re-run the FIT test suite (CRC vectors, endianness, compressed timestamps,
  hostile inputs, amplification limits) and the full regression; review the restored code for licence
  compliance (§2(a): keep proprietary notices; §3: interoperability).
- **Activation and acceptance:** a written licence position recorded in
  [fit-licensing.md](../../implementation/fit-licensing.md); the `file.fit` policy set to APPROVED_OFFLINE
  with evidence; the activation checklist passed; the register regenerated.
- **Risks and blockers:** the agreement limits use to internal business purposes (§1), restricts making FIT
  functionality available (§2(c)) and restricts distribution under licences that grant modification rights
  (§2(d)); Garmin can terminate (§9) and amend (§11(g)) the agreement.
- **Log:**
  - 2026-12-24: Owner decision to pursue FIT licensing clarification from Garmin. FIT import remains
    BLOCKED_EXTERNAL_PERMISSION; the local implementation stays on `local/fit-implementation` (not pushed).
