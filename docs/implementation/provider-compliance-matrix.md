# SDK-IMP-PROV — Provider capability and compliance matrix

Review date: 2026-12-24, with a [permission gate review](#permission-gate-review-2026-12-25) on 2026-12-25. Method: public pages only. The review itself created no accounts, accepted no
agreements and made no API calls; the owner's own registrations are in the onboarding tracker. This is engineering due diligence, **not legal review**; every row still needs the owner's
legal/terms approval (SDK-D09/D10) before any activation. "UNVERIFIED" means the fact could not be confirmed from a
public primary source.

## Summary

| Feature | Provider | Access model | Public field reference | Terms points that constrain this SDK | SDK status |
|---|---|---|---|---|---|
| HC-SDK-001 | Garmin | Cloud REST, partner program (application → evaluation environment) | No | Developer Program Agreement §5.2(o)(q): no making the API available to third parties, no combining/integrating without authorization; §5.2(t) no competing | BLOCKED_EXTERNAL_PERMISSION (partner access, written authorization) |
| HC-SDK-002 | Strava | Cloud OAuth2 REST | Yes | API Policy (eff. 2026-06-01) §5.3 bars any AI use incl. context-window ingestion; §5.4 bars combining with other data; §6.2 7-day cache; §6.3 48 h deletion reflection | **POLICY_HOLD** (reinforced) |
| HC-SDK-003 | Apple HealthKit | On-device framework | Yes | App Review 5.1.2(i) explicit consent before third-party AI disclosure; 5.1.3 no data mining/iCloud PHI | BLOCKED_EXTERNAL_PERMISSION: source policy approval, HealthKit entitlement and App Review ([device test](iphone-device-test.md) passed, without an Apple Watch) |
| HC-SDK-004 | Android Health Connect | On-device (Jetpack SDK) | Yes | 30-day history before first grant unless history permission; background read permission; Play health-apps declaration | BLOCKED_EXTERNAL_PERMISSION: source policy approval and Play declaration ([device test](android-device-test.md) passed) |
| HC-SDK-005 | Fitbit → **Google Health API** | Cloud OAuth2 (Google), restricted scopes | Partial | Fitbit Web API shut down **2026-11-02** (HTTP 410); Google Health API restricted scopes need OAuth verification + annual CASA; 100-user cap in Testing mode | BLOCKED_EXTERNAL_PERMISSION (verification/CASA); legacy Fitbit Web API target dropped |
| HC-SDK-006 | WHOOP | Cloud OAuth2 REST (v2) | Yes (OpenAPI) | Terms (eff. 2026-10-06) §4.2(3) no use for creating, testing, training or improving any AI or ML system; §4.2(2) no permanent copies beyond cache headers; §3.1(16) no competing; §5.2 public statements need approval | BLOCKED_EXTERNAL_PERMISSION (owner terms review; AI egress denied) |
| HC-SDK-007 | Oura | Cloud OAuth2 REST | Yes (OpenAPI 1.44, sandbox endpoints) | API Agreement (eff. 2026-06-08) §4/§6(g) AI training bans; §2(c) aggregators may not relay data to AI; §4(d) LLM use only through Oura's MCP Server, never for aggregators; §5(f) 72 h deletion; §4(a)(ix) no competing | **POLICY_HOLD** (reinforced) |
| HC-SDK-008 | Polar | Cloud OAuth2 REST (AccessLink v3) | Yes (swagger) | Limited License (2025-08-22) §2.2 no competing/re-licensing; §3.3 delete tokens on member request; tokens do not expire; 30-day exercise window | BLOCKED_EXTERNAL_PERMISSION (owner terms review) |
| HC-SDK-009 | COROS | Partner OAuth2 API | No (endpoint summary only) | Requires established platform and acceptance of non-public API Terms (UNVERIFIED) | BLOCKED_EXTERNAL_PERMISSION (partner access) |
| HC-SDK-010 | Samsung Health | On-device Android Data SDK (bundled library) | Yes (guide) | Without partnership only works in developer mode; SDK licence/redistribution UNVERIFIED | BLOCKED_ENVIRONMENT (vendor SDK and device test) + partner approval; no binary redistributed |
| HC-SDK-011 | Suunto | Partner OAuth2 API (portal behind sign-in) | No | Company-only access; agreement visible only in the application form (UNVERIFIED) | BLOCKED_EXTERNAL_PERMISSION (partner access) |

## Permission gate review, 2026-12-25

The owner now has development access with some providers. The question for this SDK is different: may a **public,
open-source adapter** be distributed, and may a commercial product store and combine the data? Checklist item
[A2](../guide/provider-onboarding/provider-activation-checklist.md) needs that in writing. **No cloud provider passes, so
no provider adapter was written.** "Silent" means the pages read did not address it.

| Point | Google Health API (005) | Polar (008) | WHOOP (006) | Garmin (001) |
|---|---|---|---|---|
| Terms read | Policies effective 2026-03-24 | Limited License, 2025-08-22 (§9–13 only in summary) | API Terms, effective 2026-10-06 | Not re-read; findings of 2026-12-24 stand |
| Owner's access (owner-reported) | OAuth client, Testing | Client credentials issued | App in Sandbox, 6 read scopes | Personal key only; no business access |
| Public SDK distribution | Silent | Polar's licensed materials: binary form, and sublicensing to corporate customers (§2.1). Source distribution and an open-source adapter are not addressed | Open source silent; no redistribution or sublicensing, no component that works like the API (§3.1.2–3.1.5) | Needs written authorization (§5.2(o)) |
| Commercial use and competing | Allowed for approved uses | No competing (§2.2) | No competing (§3.1.16) | No competing (§5.2(t)) |
| Storage and retention | Deletion requests must be honoured | Tokens deleted on member request (§3.3); all data destroyed on termination (§8.4); no period stated | No permanent copies; follow cache headers (§4.2.2) | See the privacy requirements |
| Combining and analytics | Limited Use rules apply | Silent | Silent | Needs authorization (§5.2(q)) |
| AI use | Silent on the pages read | Silent | No use to create, test, train or improve any AI or ML system (§4.2.3) | Needs transparency and consent (§15.10) |
| Production approval | OAuth verification and annual CASA; 100 test users and 7-day refresh tokens until then | Not stated | Tier review above 10 members; public statements need approval (§5.2) | Business programme |
| Written answer needed | SDK distribution; AI position | Source distribution; combining; AI | Open-source adapter; combining | Everything above |

- **COROS (009) and Suunto (011):** applications are pending, and their terms are not public. Nothing to review yet.
- **Strava and Oura:** see the [policy review](strava-oura-policy-decision.md). Both holds stay.
- **Samsung (010):** the Data SDK (1.1.0) has no published licence on the pages read. The owner has to read it at
  download.
- **Not re-read on 2026-12-25:** the Google API Services User Data Policy. The
  [privacy requirements](../legal/provider-privacy-requirements.md) summarise the earlier review.

## Engineering consequences applied in code
1. **AI egress is denied by default for every source** and cannot be enabled for held sources (HC-SDK-075). Strava and Oura
   policies are hard-coded as POLICY_HOLD; registration and policy override are refused.
2. **No provider-specific endpoint/field mappings are written.** For Garmin, COROS and Suunto there is no public field
   reference, so fixtures would be invented. For WHOOP, Polar and the Google Health API public specs exist, but the
   planning acceptance criteria require an approved terms/redistribution record *before* connector implementation
   (e.g. HC-SDK-001 acceptance). The generic `CloudProviderAdapter` makes each a configuration-level task once approved.
3. **Webhook signature schemes are pluggable** (HMAC-SHA256 over `timestamp + body`, hex or base64, case-insensitive
   compare), matching the publicly documented WHOOP, Polar and Oura shapes without binding to any provider (HC-SDK-053).
4. **Retention hooks** support per-source maximum ages so a consumer can encode the strictest provider obligation
   (for example 72 h deletion) in its approved `SourcePolicy` (HC-SDK-077).
5. **Cross-source deduplication is non-destructive and per-source opt-in** for merging, consistent with terms that
   restrict combining provider data (HC-SDK-057/058).

## Primary sources consulted
- Garmin: developer.garmin.com/gc-developer-program/overview/ and …/enterprise/health-api/; Developer Program Agreement PDF (FRM-0952 Rev. B) on developerportal.garmin.com
- Strava: strava.com/legal/api, strava.com/legal/api_policy, developers.strava.com/docs/{authentication,webhooks,rate-limits}/
- Apple: developer.apple.com/documentation/HealthKit/authorizing-access-to-health-data; developer.apple.com/app-store/review/guidelines/
- Android: developer.android.com/health-and-fitness/health-connect/{architecture,read-data,publish}
- Google Health API: developers.google.com/health/{about,migration,app-verification}; …/policies/health-api-developer-user-data-policy
- WHOOP: developer.whoop.com/docs/developing/{overview,oauth,webhooks,rate-limiting}/; developer.whoop.com/api-terms-of-use/
- Oura: cloud.ouraring.com/legal/api-agreement; cloud.ouraring.com/v2/docs; cloud.ouraring.com/docs/authentication
- Polar: polar.com/accesslink-api/; polar.com/en/legal/polar-api-agreement
- COROS: support.coros.com articles 17085887816340 and 53181766856724
- Samsung: developer.samsung.com/health/data/{overview,process,faq}.html
- Suunto: apizone.suunto.com/

Re-check trigger: any agreement version change, before any activation request, and at least every 90 days (R09).
