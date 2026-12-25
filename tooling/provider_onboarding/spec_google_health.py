"""Google Health API development collection (HC-SDK-005). Read-only; owner-run only; never run in CI.

Sources (checked 2026-12-24): developers.google.com/health/{reference/rest, scopes, data-types, endpoints,
rate-limits, app-verification, setup, webhooks}, the v4 discovery document, and
developers.google.com/identity/protocols/oauth2. Filter fields not shown verbatim in Google's examples are marked
INFERRED in the request description and must be checked against the discovery document before relying on them.
"""

from __future__ import annotations

import assertions as A
from postman_lib import NOAUTH, Collection, Folder, Param, Req, oauth2_auth

F = ("HC-SDK-005",)
BASE = "{{google_health_base_url}}/{{google_health_api_version}}/users/me"
DP = BASE + "/dataTypes"

SCOPES = " ".join(
    "https://www.googleapis.com/auth/googlehealth." + s
    for s in (
        "profile.readonly",
        "activity_and_fitness.readonly",
        "health_metrics_and_measurements.readonly",
        "sleep.readonly",
    )
)

AUTH = oauth2_auth(
    {
        "grant_type": "authorization_code_with_pkce",
        "challengeAlgorithm": "S256",
        "authUrl": "{{google_oauth_auth_url}}",
        "accessTokenUrl": "{{google_oauth_token_url}}",
        "clientId": "{{vault:google-health-client-id}}",
        "clientSecret": "{{vault:google-health-client-secret}}",
        "scope": "{{google_health_scopes}}",
        "redirect_uri": "{{google_health_redirect_uri}}",
        "useBrowser": True,
        "client_authentication": "body",
        "addTokenTo": "header",
        "tokenName": "google-health-dev-local",
        "authRequestParams": [
            {"key": "access_type", "value": "offline", "enabled": True, "send_as": "request_url"},
            {"key": "prompt", "value": "consent", "enabled": True, "send_as": "request_url"},
        ],
    }
)

COLLECTION_TESTS = A.google_error_model()


def _time_filter(field: str) -> str:
    return f'{field} >= "{{{{sync_start_time}}}}" AND {field} < "{{{{sync_end_time}}}}"'


def _list(
    name: str,
    data_type: str,
    filt: str | None,
    union: str,
    note: str,
    *,
    page: str = "{{google_page_size}}",
    extra: tuple[str, ...] = (),
    all_sources: bool = False,
) -> Req:
    query = [Param("pageSize", page, "Max 10000 (exercise and sleep: max 25)")]
    if filt:
        query.append(Param("filter", filt, "AIP-160 filter; time window from the environment"))
    if all_sources:
        query.append(Param("dataSourceFamily", "{{google_data_source_family}}", "all-sources includes legacy Fitbit"))
    return Req(
        name=name,
        method="GET",
        url=f"{DP}/{data_type}/dataPoints",
        description=f"`dataTypes/{data_type}/dataPoints` list. {note}",
        query=tuple(query),
        tests=(
            *A.PARSE,
            *A.status(200),
            *A.json_content(),
            *A.array_or_empty("['dataPoints']", "dataPoints", ("name", "dataSource")),
            "if (code === 200 && (body.dataPoints || []).length) pm.test("
            f"'data points carry the {union} union field', () =>",
            f"  pm.expect(body.dataPoints[0]).to.have.property('{union}'));",
            *A.cursor("nextPageToken", "google_next_page_token"),
            *extra,
        ),
        features=F,
    )


SOURCE_CHECK = (
    "const PLATFORMS = ['FITBIT', 'FITBIT_WEB_API', 'HEALTH_CONNECT', 'HEALTH_KIT', 'FIT', 'NEST', 'GOOGLE_WEB_API',",
    "  'GOOGLE_PARTNER_INTEGRATION', 'PLATFORM_UNSPECIFIED'];",
    "if (code === 200)",
    "  pm.test('every dataSource.platform is a documented value (legacy Fitbit origins included)', () =>",
    "  (body.dataPoints || []).forEach(p => { if (p.dataSource && p.dataSource.platform)",
    "    pm.expect(PLATFORMS).to.include(p.dataSource.platform); }));",
)

AUTH_DOC = """\
Postman's OAuth 2.0 helper does the authorization-code + PKCE flow. Open the collection's **Authorization** tab,
press **Get New Access Token**, sign in with the *test user* (a personal Google Account added under Audience),
consent, then **Use Token**.

* Callback: `https://oauth.pstmn.io/v1/browser-callback` ("Authorize using browser"). Register exactly this URI on
  the development OAuth client.
* `access_type=offline` and `prompt=consent` are sent so a refresh token is issued.
* Leave **Share token** off. Tokens stay in this Postman app only.
* **Testing mode:** with External user type and Testing publishing status, Google issues refresh tokens that expire
  after **7 days**. Re-authorize weekly. Google also limits each account to 100 refresh tokens per client.
"""

COLLECTION = Collection(
    name="KORAS Google Health Development",
    description=(
        "Owner-run, read-only development requests for the **Google Health API v4** (successor of the retired Fitbit "
        "Web API), for HC-SDK-005 onboarding. Run requests manually, one by one. A successful request is "
        "connectivity evidence only. It is not provider authorization, verification, CASA clearance or feature "
        "completion.\n\nSecrets come only from Postman Local Vault (`google-health-client-id`, "
        "`google-health-client-secret`). Non-secret settings come from the environment. No project ID, account "
        "identifier or health record is stored in this file.\n\nSee VAULT-SETUP.md and PROVIDER-REGISTRATION.md."
    ),
    auth=AUTH,
    tests=COLLECTION_TESTS,
    items=[
        Folder(
            "01 Authentication and authorization",
            AUTH_DOC,
            (
                Req(
                    "Reject request without a token (expect 401)",
                    "GET",
                    BASE + "/identity",
                    "Sends no Authorization header to confirm the API rejects anonymous calls (401 UNAUTHENTICATED).",
                    auth=NOAUTH,
                    tests=(*A.PARSE, *A.status(401)),
                    features=F,
                ),
            ),
        ),
        Folder(
            "02 Token generation",
            "No request is needed: use **Get New Access Token** on the collection Authorization tab (see folder 01). "
            "The helper exchanges the code at `{{google_oauth_token_url}}` with the PKCE verifier.",
        ),
        Folder(
            "03 Token refresh",
            "Keep **Auto-refresh token** on in the OAuth 2.0 helper; Postman refreshes with the stored refresh token. "
            "The manual request below is optional: it needs the refresh token saved in Local Vault as "
            "`google-health-refresh-token`. Delete that vault entry after the test.",
            (
                Req(
                    "Refresh access token (manual, optional)",
                    "POST",
                    "{{google_oauth_token_url}}",
                    "grant_type=refresh_token at Google's token endpoint. The new token is checked, never printed.",
                    auth=NOAUTH,
                    form=(
                        Param("grant_type", "refresh_token"),
                        Param("refresh_token", "{{vault:google-health-refresh-token}}"),
                        Param("client_id", "{{vault:google-health-client-id}}"),
                        Param("client_secret", "{{vault:google-health-client-secret}}"),
                    ),
                    tests=(
                        *A.PARSE,
                        *A.status(200),
                        "pm.test('refresh returns a bearer access token with a lifetime', () => {",
                        "  pm.expect(body.access_token).to.be.a('string').and.not.empty;",
                        "  pm.expect(Number(body.expires_in)).to.be.above(0);",
                        "  pm.expect(String(body.token_type).toLowerCase()).to.eql('bearer'); });",
                        "if (code === 400)",
                        "  pm.test('400 invalid_grant: refresh token expired (7 days in Testing) or revoked', () =>",
                        "  pm.expect(body && body.error).to.eql('invalid_grant'));",
                    ),
                    features=F,
                ),
            ),
        ),
        Folder(
            "04 Token revocation",
            "Revokes the refresh token kept in Local Vault (and every access token derived from it). Run only when you "
            "deliberately end a test session. Users can also remove access at myaccount.google.com/permissions.",
            (
                Req(
                    "Revoke token (manual)",
                    "POST",
                    "{{google_oauth_revoke_url}}",
                    "Google OAuth 2.0 revocation endpoint. Revokes your own test grant; it deletes no health data.",
                    auth=NOAUTH,
                    form=(Param("token", "{{vault:google-health-refresh-token}}"),),
                    tests=(*A.PARSE, *A.status(200)),
                    features=F,
                ),
            ),
        ),
        Folder(
            "05 Account identity",
            "",
            (
                Req(
                    "Get identity",
                    "GET",
                    BASE + "/identity",
                    "users.getIdentity. Returns `name`, `healthUserId` and, for migrated Fitbit accounts, "
                    "`legacyUserId`. Values are checked for presence only and are never stored or printed. "
                    "400 FAILED_PRECONDITION / ACCOUNT_NOT_LINKED means the Google account has no Google Health link.",
                    tests=(
                        *A.PARSE,
                        *A.status(200),
                        *A.json_content(),
                        *A.required_fields("", ("name", "healthUserId"), "identity"),
                    ),
                    features=F,
                ),
            ),
        ),
        Folder(
            "06 User profile",
            "",
            (
                Req(
                    "Get profile",
                    "GET",
                    BASE + "/profile",
                    "users.getProfile (scope googlehealth.profile.readonly).",
                    tests=(*A.PARSE, *A.status(200), *A.json_content(), *A.required_fields("", ("name",), "profile")),
                    features=F,
                ),
            ),
        ),
        Folder(
            "07 Device information",
            "`GET /v4/users/me/pairedDevices` needs `googlehealth.settings.readonly`, which is **not** in the approved "
            "scope set. No request is included. Add the scope only after you decide you need it and the consent "
            "screen and verification records are updated.",
        ),
        Folder(
            "08 Activities",
            "",
            (
                _list(
                    "Exercise sessions (historical)",
                    "exercise",
                    _time_filter("exercise.interval.start_time"),
                    "exercise",
                    "Page size max 25. Filter field INFERRED from the documented `steps.interval.start_time` pattern.",
                    page="25",
                ),
            ),
        ),
        Folder(
            "09 Steps and movement",
            "",
            (
                _list(
                    "Steps",
                    "steps",
                    _time_filter("steps.interval.start_time"),
                    "steps",
                    "Filter as documented by Google.",
                ),
                _list(
                    "Distance",
                    "distance",
                    _time_filter("distance.interval.start_time"),
                    "distance",
                    "Filter field INFERRED from the steps pattern.",
                ),
            ),
        ),
        Folder(
            "10 Heart rate",
            "",
            (
                _list(
                    "Heart rate samples",
                    "heart-rate",
                    _time_filter("heart_rate.sample_time.physical_time"),
                    "heartRate",
                    "Filter field INFERRED from the documented `weight.sample_time.physical_time` pattern.",
                ),
            ),
        ),
        Folder(
            "11 Resting heart rate",
            "",
            (
                _list(
                    "Daily resting heart rate",
                    "daily-resting-heart-rate",
                    'dailyRestingHeartRate.date >= "{{sync_start_date}}" AND dailyRestingHeartRate.date < '
                    '"{{sync_end_date}}"',
                    "dailyRestingHeartRate",
                    "Filter field INFERRED from the documented `dailyHeartRateVariability.date` pattern.",
                ),
            ),
        ),
        Folder(
            "12 Sleep",
            "",
            (
                _list(
                    "Sleep sessions",
                    "sleep",
                    _time_filter("sleep.interval.end_time"),
                    "sleep",
                    "Page size max 25. `sleep.interval.end_time` is documented. `dataSourceFamily` is not supported "
                    "for sleep.",
                    page="25",
                ),
            ),
        ),
        Folder(
            "13 HRV",
            "",
            (
                _list(
                    "Daily heart rate variability",
                    "daily-heart-rate-variability",
                    'dailyHeartRateVariability.date >= "{{sync_start_date}}" AND dailyHeartRateVariability.date < '
                    '"{{sync_end_date}}"',
                    "dailyHeartRateVariability",
                    "Filter as documented by Google.",
                ),
            ),
        ),
        Folder(
            "14 VO2 max",
            "",
            (
                _list(
                    "Daily VO2 max",
                    "daily-vo2-max",
                    'dailyVo2Max.date >= "{{sync_start_date}}" AND dailyVo2Max.date < "{{sync_end_date}}"',
                    "dailyVo2Max",
                    "Filter field INFERRED from the daily HRV pattern.",
                ),
            ),
        ),
        Folder(
            "15 Recovery, stress and Body Battery",
            "The Google Health API v4 publishes no recovery score, stress score or Body Battery equivalent. No request "
            "is included; see CAPABILITY-MATRIX.md. (HRV and resting heart rate are the nearest documented signals.)",
        ),
        Folder(
            "16 Calories",
            "`total-calories` supports only rollUp and dailyRollUp. Maximum range for rollUp is 14 days for this type.",
            (
                Req(
                    "Total calories, hourly roll-up",
                    "POST",
                    DP + "/total-calories/dataPoints:rollUp",
                    "dataPoints:rollUp is a read-only aggregation sent as POST. Body fields (range.startTime/endTime, "
                    "windowSize) are verbatim from the v4 discovery document.",
                    raw_json=(
                        '{\n  "range": {"startTime": "{{sync_start_time}}", "endTime": "{{sync_end_time}}"},\n'
                        '  "windowSize": "3600s",\n  "pageSize": 168\n}'
                    ),
                    headers=(Param("Content-Type", "application/json"),),
                    tests=(
                        *A.PARSE,
                        *A.status(200),
                        *A.json_content(),
                        *A.array_or_empty("['rollupDataPoints']", "rollupDataPoints"),
                        *A.cursor("nextPageToken", "google_next_page_token"),
                    ),
                    features=F,
                ),
            ),
        ),
        Folder(
            "17 Pagination",
            "Every list request stores `nextPageToken` in the environment current value `google_next_page_token`. "
            "Run a list request, then this one. It is skipped when there is no next page.",
            (
                Req(
                    "Steps, next page",
                    "GET",
                    DP + "/steps/dataPoints",
                    "Uses the stored page token with the same filter. 400 INVALID_PAGE_TOKEN means the filter changed.",
                    query=(
                        Param("pageSize", "{{google_page_size}}"),
                        Param("filter", _time_filter("steps.interval.start_time")),
                        Param("pageToken", "{{google_next_page_token}}"),
                    ),
                    prerequest=("if (!pm.environment.get('google_next_page_token')) pm.execution.skipRequest();",),
                    tests=(
                        *A.PARSE,
                        *A.status(200),
                        *A.array_or_empty("['dataPoints']", "dataPoints"),
                        *A.cursor("nextPageToken", "google_next_page_token"),
                    ),
                    features=F,
                ),
            ),
        ),
        Folder(
            "18 Date-range filtering and empty responses",
            "",
            (
                Req(
                    "Steps, empty future window (expect empty result)",
                    "GET",
                    DP + "/steps/dataPoints",
                    "A window in 2099 must return 200 with no data points (the array may be omitted).",
                    query=(
                        Param("pageSize", "10"),
                        Param(
                            "filter",
                            'steps.interval.start_time >= "2099-01-01T00:00:00Z" AND steps.interval.start_time < '
                            '"2099-01-02T00:00:00Z"',
                        ),
                    ),
                    tests=(
                        *A.PARSE,
                        *A.status(200),
                        "pm.test('empty window returns no data points', () =>",
                        "  pm.expect((body && body.dataPoints) || []).to.have.length(0));",
                    ),
                    features=F,
                ),
            ),
        ),
        Folder(
            "19 Historical synchronization and reconciliation",
            "Manual, bounded windows only; there is no bulk download. Widen `sync_start_time` step by step. "
            "`dataPoints:reconcile` returns de-duplicated points across sources.",
            (
                Req(
                    "Steps, reconciled across sources",
                    "GET",
                    DP + "/steps/dataPoints:reconcile",
                    "dataPoints:reconcile with the same filter as the list request.",
                    query=(
                        Param("pageSize", "{{google_page_size}}"),
                        Param("filter", _time_filter("steps.interval.start_time")),
                    ),
                    tests=(
                        *A.PARSE,
                        *A.status(200),
                        *A.array_or_empty("['dataPoints']", "dataPoints"),
                        *A.cursor("nextPageToken", "google_next_page_token"),
                    ),
                    features=F,
                ),
                _list(
                    "Steps from all sources (historical Fitbit origin check)",
                    "steps",
                    _time_filter("steps.interval.start_time"),
                    "steps",
                    "`dataSourceFamily=users/me/dataSourceFamilies/all-sources`. Checks that `dataSource.platform` "
                    "uses documented values, including FITBIT and FITBIT_WEB_API for migrated history.",
                    extra=SOURCE_CHECK,
                    all_sources=True,
                ),
                Req(
                    "Daily steps roll-up",
                    "POST",
                    DP + "/steps/dataPoints:dailyRollUp",
                    "Read-only aggregation sent as POST. `range` is a CivilTimeInterval (`start`/`end`, verbatim); "
                    "the nested `date` {year, month, day} shape is from the discovery summary, so verify before use.",
                    raw_json=(
                        '{\n  "range": {\n    "start": {"date": {"year": {{sync_start_year}}, "month": '
                        '{{sync_start_month}}, "day": {{sync_start_day}}}},\n    "end": {"date": {"year": '
                        '{{sync_end_year}}, "month": {{sync_end_month}}, "day": {{sync_end_day}}}}\n  },\n'
                        '  "windowSizeDays": 1\n}'
                    ),
                    headers=(Param("Content-Type", "application/json"),),
                    tests=(*A.PARSE, *A.status(200), *A.array_or_empty("['rollupDataPoints']", "rollupDataPoints")),
                    features=F,
                ),
            ),
        ),
        Folder(
            "20 Webhooks",
            "Google Health webhooks need a project-level subscriber (`POST /v4/projects/{projectNumber}/subscribers`) "
            "with a public HTTPS endpoint and a verification handshake. That is a write and needs your project number, "
            "so no request is included. Configure it only in the private service after approval.",
        ),
        Folder(
            "21 API error handling",
            "The collection-level test script classifies every 4xx/5xx with the google.rpc.Status model: 401 "
            "UNAUTHENTICATED, 403 PERMISSION_DENIED (MISSING_OAUTH_SCOPE, DATA_ACCESS_DENIED), 429 "
            "RESOURCE_EXHAUSTED (per-user limit 300/min; unverified apps 100 users).",
            (
                Req(
                    "Invalid filter (expect 400)",
                    "GET",
                    DP + "/steps/dataPoints",
                    "A malformed filter must be rejected with 400 INVALID_ARGUMENT.",
                    query=(Param("filter", "steps.interval.start_time >>> not-a-time"),),
                    tests=(*A.PARSE, *A.status(400)),
                    features=F,
                ),
                Req(
                    "Invalid page token (expect 400)",
                    "GET",
                    DP + "/steps/dataPoints",
                    "A forged page token must be rejected (reason INVALID_PAGE_TOKEN).",
                    query=(Param("pageToken", "not-a-real-page-token"),),
                    tests=(*A.PARSE, *A.status(400)),
                    features=F,
                ),
            ),
        ),
    ],
)
