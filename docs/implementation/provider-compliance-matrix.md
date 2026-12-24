# SDK-IMP-PROV — Provider capability and compliance matrix

Review date: 2026-12-24. Method: public pages only. No accounts created, no agreements accepted, no API calls, no
applications registered. This is engineering due diligence, **not legal review**; every row still needs the owner's
legal/terms approval (SDK-D09/D10) before any activation. "UNVERIFIED" means the fact could not be confirmed from a
public primary source.

## Summary

| Feature | Provider | Access model | Public field reference | Terms points that constrain this SDK | SDK status |
|---|---|---|---|---|---|
| HC-SDK-001 | Garmin | Cloud REST, partner program (application → evaluation environment) | No | Developer Program Agreement §5.2(o)(q): no making the API available to third parties, no combining/integrating without authorization; §5.2(t) no competing | BLOCKED_EXTERNAL_PERMISSION (partner access, written authorization) |
| HC-SDK-002 | Strava | Cloud OAuth2 REST | Yes | API Policy (eff. 2026-06-01) §5.3 bars any AI use incl. context-window ingestion; §5.4 bars combining with other data; §6.2 7-day cache; §6.3 48 h deletion reflection | **POLICY_HOLD** (reinforced) |
| HC-SDK-003 | Apple HealthKit | On-device framework | Yes | App Review 5.1.2(i) explicit consent before third-party AI disclosure; 5.1.3 no data mining/iCloud PHI | BLOCKED_ENVIRONMENT + platform entitlement |
| HC-SDK-004 | Android Health Connect | On-device (Jetpack SDK) | Yes | 30-day history before first grant unless history permission; background read permission; Play health-apps declaration | BLOCKED_ENVIRONMENT + Play declaration |
| HC-SDK-005 | Fitbit → **Google Health API** | Cloud OAuth2 (Google), restricted scopes | Partial | Fitbit Web API shut down **2026-11-02** (HTTP 410); Google Health API restricted scopes need OAuth verification + annual CASA; 100-user cap unverified | BLOCKED_EXTERNAL_PERMISSION (verification/CASA); legacy Fitbit Web API target dropped |
| HC-SDK-006 | WHOOP | Cloud OAuth2 REST (v2) | Yes (OpenAPI) | Terms (eff. 2026-10-06) §4.2(3) no LLM training; §4.2(2) no permanent copies beyond cache headers; §3.1(16) no competing; §5.2 public statements need approval | BLOCKED_EXTERNAL_PERMISSION (owner terms review; AI egress denied) |
| HC-SDK-007 | Oura | Cloud OAuth2 REST | Yes (OpenAPI 1.44, sandbox endpoints) | API Agreement (eff. 2026-06-08) §4/§6(g) AI training bans; §2(c) aggregators may not relay data to AI; §5(f) 72 h deletion; §4(a)(ix) no competing | **POLICY_HOLD** (reinforced) |
| HC-SDK-008 | Polar | Cloud OAuth2 REST (AccessLink v3) | Yes (swagger) | Limited License (2025-08-22) §2.2 no competing/re-licensing; §3.3 delete tokens on member request; tokens do not expire; 30-day exercise window | BLOCKED_EXTERNAL_PERMISSION (owner terms review) |
| HC-SDK-009 | COROS | Partner OAuth2 API | No (endpoint summary only) | Requires established platform and acceptance of non-public API Terms (UNVERIFIED) | BLOCKED_EXTERNAL_PERMISSION (partner access) |
| HC-SDK-010 | Samsung Health | On-device Android Data SDK (bundled library) | Yes (guide) | Without partnership only works in developer mode; SDK licence/redistribution UNVERIFIED | BLOCKED_ENVIRONMENT + partner approval; no binary redistributed |
| HC-SDK-011 | Suunto | Partner OAuth2 API (portal behind sign-in) | No | Company-only access; agreement visible only in the application form (UNVERIFIED) | BLOCKED_EXTERNAL_PERMISSION (partner access) |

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
