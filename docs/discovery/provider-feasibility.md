# SDK-DIS-001 — Preliminary discovery and feasibility

Research date: 2026-12-24 (official provider documentation surfaced during current planning). This is preliminary source discovery, not full contract review or provider access verification. All live integrations remain disabled. No developer apps or credentials created; no API calls made.

| ID | Candidate route and current source observation | Planning disposition | Primary official entry point |
|---|---|---|---|
| 001 | Garmin Health API describes approved evaluation access and consented health sync; Activity API and entitlement need separate verification | Conditional | https://developer.garmin.com/gc-developer-program/enterprise/health-api/ |
| 002 | Strava 2026 API agreement limits competing/replicating apps and disclosure to the authorizing user; public SDK/AI rights not established | Policy hold; preserve earlier exclusion pending reconciliation | https://www.strava.com/legal/api?hl=en |
| 003 | Apple HealthKit authorization is device/app based and type-specific; native bridge, not server-side access | Conditional mobile | https://developer.apple.com/documentation/HealthKit/authorizing-access-to-health-data |
| 004 | Android Health Connect architecture is on-device, permission-controlled and includes supported change mechanisms; native bridge | Conditional mobile | https://developer.android.com/health-and-fitness/health-connect/architecture |
| 005 | Fitbit developer documentation describes Web API and OAuth with platform terms; verify transition/version, endpoint availability and public adapter rights | Conditional | https://dev.fitbit.com/reference/web-api/explore/ |
| 006 | WHOOP official API docs show OAuth scopes and app workflow; terms updated Oct 6 2026; assess restricted uses, release/AI permissions separately | Conditional; no AI approval | https://developer.whoop.com/docs/developing/overview/ and https://developer.whoop.com/api-terms-of-use/ |
| 007 | Oura API and MCP agreement effective June 8 2026 restricts competing/replicating products, actual permitted integration/disclosure unresolved | Policy hold; preserve earlier exclusion pending reconciliation | https://cloud.ouraring.com/legal/api-agreement |
| 008 | Polar AccessLink docs describe OAuth and required consents; choose supported endpoint/version after entitlement/terms check | Conditional | https://www.polar.com/accesslink-api/ and https://www.polar.com/polar-api-v4/ |
| 009 | COROS official onboarding describes multi-user Partner API access and separate MCP offering; not interchangeable without rights review | Conditional | https://support.coros.com/hc/en-us/articles/17085887816340-Submit-an-API-Application |
| 010 | Samsung Health Data SDK describes native Android library and app registration; public redistribution of vendor library not established | Conditional mobile | https://developer.samsung.com/health/data/overview.html and https://developer.samsung.com/health/data/process.html |
| 011 | Suunto API developer portal describes partner onboarding and development environment; terms, rate/usage limits and public adapter rights unresolved | Conditional | https://apizone.suunto.com/ |
| 012–015 | Offline authorized file inputs; each format/parser requires compatibility, licensing, user data rights and fixture-origin checks | Proposed file-first MVP, pending approval | FIT format/library selected only after review; GPX/TCX/CSV/JSON format specifications and parser licenses to be selected in SDK-D11 |

## Required P0 closure work
For each candidate collect exact primary terms version/date, approval/entitlement scope, allowed use cases, redistribution/source adapter rights, storage/retention/deletion, AI/disclosure and derived-data restrictions, applicable product/app requirements, endpoint/data-type scope, rates/backfill/history, sandbox rights, and re-check triggers. Full primary texts and counsel/owner rulings must be recorded privately as needed. If terms cannot be verified or conflict with intended use, leave source disabled with hold or defer status. Do not bypass restricted APIs using scrapers, unofficial libraries, user credentials, official MCP, imported vendor data or other intermediaries.

Proposed technical spike (only after owner authorizes execution): synthetic adapter + offline parser, schema and policy contracts; no provider accounts necessary. Seek file-first developer demand feedback separately; no public claims until approved.
