"""KORAS Provider Onboarding collection (HC-SDK-001..012). Gated templates and documentation-only folders.

Endpoint templates are included only where the provider publishes them (checked 2026-12-24):
WHOOP developer.whoop.com/api; Polar www.polar.com/accesslink-api; Suunto apizone.suunto.com/how-to-start; Garmin
business OAuth2PKCE.pdf (developerportal.garmin.com). Every template sits behind an activation gate and is skipped
until a recorded approval reference exists. COROS, Strava, Oura, native platforms and FIT are documentation only.
"""

from __future__ import annotations

import assertions as A
from postman_lib import Collection, Folder, Param, Req, oauth2_auth

HELD_NOTE = (
    "**POLICY HOLD. No request exists in this folder and none may be added.** Do not create a developer app, "
    "personal token, MCP connection or aggregator route to work around the hold. The hold is lifted only by a "
    "recorded, legitimate resolution that covers the actual use, plus a separately reviewed code change."
)


def _oauth(prefix: str, vault: str, *, pkce: bool = False, client_auth: str = "body") -> dict[str, object]:
    params: dict[str, object] = {
        "grant_type": "authorization_code_with_pkce" if pkce else "authorization_code",
        "authUrl": f"{{{{{prefix}_oauth_auth_url}}}}",
        "accessTokenUrl": f"{{{{{prefix}_oauth_token_url}}}}",
        "clientId": f"{{{{vault:{vault}-client-id}}}}",
        "clientSecret": f"{{{{vault:{vault}-client-secret}}}}",
        "scope": f"{{{{{prefix}_scopes}}}}",
        "redirect_uri": f"{{{{{prefix}_redirect_uri}}}}",
        "useBrowser": True,
        "client_authentication": client_auth,
        "addTokenTo": "header",
        "tokenName": f"{vault}-local",
    }
    if pkce:
        params["challengeAlgorithm"] = "S256"
    return oauth2_auth(params)


def _get(
    name: str,
    url: str,
    desc: str,
    features: tuple[str, ...],
    *,
    query: tuple[Param, ...] = (),
    headers: tuple[Param, ...] = (),
    checks: tuple[str, ...] = (),
) -> Req:
    return Req(
        name=name,
        method="GET",
        url=url,
        description=desc,
        query=query,
        headers=headers,
        tests=(*A.PARSE, *A.status(200), *A.json_content(), *checks),
        features=features,
    )


# --- WHOOP (HC-SDK-006) ---------------------------------------------------------------------------------------
W = ("HC-SDK-006",)
WB = "{{whoop_base_url}}/v2"
W_PAGE = (
    Param("limit", "{{whoop_page_limit}}", "Max 25"),
    Param("start", "{{sync_start_time}}", "Inclusive, ISO 8601"),
    Param("end", "{{sync_end_time}}", "Exclusive, ISO 8601"),
)
W_COLL = (*A.array_or_empty("['records']", "records"), *A.cursor("next_token", "whoop_next_token"))

WHOOP = Folder(
    "WHOOP (HC-SDK-006) gated",
    "Templates from WHOOP's public v2 API reference. **Skipped** until `whoop_activation_approval_ref` holds a "
    "recorded approval (`APPROVAL-...`). Rate limits: 100 requests/min and 10,000/day (headers X-RateLimit-*). "
    "Not included: `DELETE /v2/user/access` (revocation, a write) and `/v2/partner/*` (Trusted Partner only). "
    "Revoke from the WHOOP app or developer dashboard instead.",
    (
        _get(
            "Basic profile",
            WB + "/user/profile/basic",
            "Scope read:profile.",
            W,
            checks=A.required_fields("", ("user_id",), "profile"),
        ),
        _get("Body measurement", WB + "/user/measurement/body", "Scope read:body_measurement.", W),
        _get("Cycles (strain, calories)", WB + "/cycle", "Scope read:cycles.", W, query=W_PAGE, checks=W_COLL),
        _get(
            "Recovery (recovery score, resting HR, HRV)",
            WB + "/recovery",
            "Scope read:recovery.",
            W,
            query=W_PAGE,
            checks=W_COLL,
        ),
        _get("Sleep", WB + "/activity/sleep", "Scope read:sleep.", W, query=W_PAGE, checks=W_COLL),
        _get("Workouts", WB + "/activity/workout", "Scope read:workout.", W, query=W_PAGE, checks=W_COLL),
        Req(
            "Workouts, next page",
            "GET",
            WB + "/activity/workout",
            "Uses `whoop_next_token` from the previous collection response; skipped without one.",
            query=(*W_PAGE, Param("nextToken", "{{whoop_next_token}}")),
            prerequest=("if (!pm.environment.get('whoop_next_token')) pm.execution.skipRequest();",),
            tests=(*A.PARSE, *A.status(200), *W_COLL),
            features=W,
        ),
    ),
    prerequest=A.activation_gate("whoop", "WHOOP"),
    auth=_oauth("whoop", "whoop"),
)

# --- Polar (HC-SDK-008) ---------------------------------------------------------------------------------------
P = ("HC-SDK-008",)
PB = "{{polar_base_url}}/v3"
POLAR = Folder(
    "Polar AccessLink v3 (HC-SDK-008) gated",
    "Read-only templates from the public AccessLink v3 reference (non-transactional endpoints). **Skipped** until "
    "`polar_activation_approval_ref` holds a recorded approval. Polar needs a one-time user registration "
    "(`POST /v3/users`, a write) after consent. It is deliberately not included; do it once, by hand, only after "
    "approval. Not included: deregistration `DELETE /v3/users/{user-id}`, the deprecated transactional endpoints "
    "(their commit deletes queued data) and webhook management (writes). Polar tokens do not expire. Delete them "
    "on member request (licence §3.3).",
    (
        _get("Exercises (last 30 days)", PB + "/exercises", "Non-transactional exercise list.", P),
        _get("Daily activity", PB + "/users/activities", "Daily activity summaries.", P),
        _get(
            "Continuous heart rate (range)",
            PB + "/users/continuous-heart-rate",
            "Date range query.",
            P,
            query=(Param("from", "{{sync_start_date}}"), Param("to", "{{sync_end_date}}")),
        ),
        _get("Sleep", PB + "/users/sleep", "Sleep (Sleep Plus Stages).", P),
        _get("Nightly Recharge (HRV / ANS recovery)", PB + "/users/nightly-recharge", "Recovery equivalent.", P),
        _get(
            "Cardio load (range)",
            PB + "/users/cardio-load/date",
            "Date range query.",
            P,
            query=(Param("from", "{{sync_start_date}}"), Param("to", "{{sync_end_date}}")),
        ),
        _get("Physical info", PB + "/users/physical-info", "Profile-type physical information.", P),
    ),
    prerequest=A.activation_gate("polar", "Polar"),
    auth=_oauth("polar", "polar", client_auth="header"),
)

# --- Suunto (HC-SDK-011) --------------------------------------------------------------------------------------
S = ("HC-SDK-011",)
SUUNTO = Folder(
    "Suunto (HC-SDK-011) gated",
    "Partner-only. The public pages show the OAuth endpoints, the `Ocp-Apim-Subscription-Key` header and one "
    "endpoint (`/v2/workouts`). The full reference is behind the API Zone sign-in, so no other endpoint is "
    "templated. **Skipped** until `suunto_activation_approval_ref` holds a recorded approval. Use the primary "
    "subscription key; keep the secondary key for rotation only.",
    (
        _get(
            "Workouts",
            "{{suunto_base_url}}/v2/workouts",
            "Two-part authentication: user OAuth bearer token plus subscription key from Local Vault.",
            S,
            headers=(Param("Ocp-Apim-Subscription-Key", "{{vault:suunto-subscription-key-primary}}"),),
        ),
    ),
    prerequest=A.activation_gate("suunto", "Suunto"),
    auth=_oauth("suunto", "suunto", client_auth="header"),
)

# --- Garmin business (HC-SDK-001) -----------------------------------------------------------------------------
G = ("HC-SDK-001",)
GARMIN = Folder(
    "Garmin Connect Developer Program (HC-SDK-001) gated",
    "Business program only. OAuth 2.0 PKCE endpoints and the two account endpoints below are from Garmin's public "
    "*OAuth2.0 PKCE Specification*. Summary and backfill endpoints (`/wellness-api/rest/dailies`, sleeps, hrv, "
    "stressDetails, userMetrics, activities) are documented only in the partner portal, so they are **not** "
    "templated here. Add them after approval, from the issued reference. Not included: deregistration "
    "`DELETE /wellness-api/rest/user/registration` (a write; mandatory when the app offers Disconnect). "
    "**The Garmin Personal API is a different, noncommercial product and must never be used for this feature.**",
    (
        _get(
            "User ID",
            "{{garmin_business_base_url}}/wellness-api/rest/user/id",
            "Returns `userId`. Never printed.",
            G,
            checks=A.required_fields("", ("userId",), "user id"),
        ),
        _get(
            "User permissions",
            "{{garmin_business_base_url}}/wellness-api/rest/user/permissions",
            "Permissions granted by the user (for example HEALTH_EXPORT, ACTIVITY_EXPORT).",
            G,
            checks=("if (code === 200) pm.test('permissions is an array', () => pm.expect(body).to.be.an('array'));",),
        ),
    ),
    prerequest=A.activation_gate("garmin_business", "Garmin business program"),
    auth=_oauth("garmin_business", "garmin-business", pkce=True),
)

DOC_FOLDERS = (
    Folder(
        "Google Health API (HC-SDK-005): see separate collection",
        "Use the **KORAS Google Health Development** collection. A Google OAuth development client exists "
        "(External, Testing, read-only scopes). Production use needs OAuth verification and an annual CASA "
        "assessment for restricted scopes. Unverified apps are capped at 100 users.",
    ),
    Folder(
        "Garmin Personal API: private collection only",
        "The owner's personal, noncommercial Garmin Connect Personal API experiment lives in a **private** collection "
        "that is not published. It does not validate, unblock or substitute for HC-SDK-001.",
    ),
    Folder(
        "COROS (HC-SDK-009) documentation only",
        "COROS partner API documentation and endpoints are shared only after partner approval. No public endpoint "
        "reference exists, so no request is templated. Apply via the official *Submit an API Application* article "
        "(support.coros.com) and email the API team address given there. The COROS MCP route is not a "
        "substitute for partner authorization.",
    ),
    Folder("Strava (HC-SDK-002) POLICY HOLD", HELD_NOTE + "\n\nReason: Strava API Policy §5.3 (no AI use) and §5.4."),
    Folder("Oura (HC-SDK-007) POLICY HOLD", HELD_NOTE + "\n\nReason: Oura API Agreement §2(c), §4, §6(g)."),
    Folder(
        "Apple HealthKit (HC-SDK-003) native device testing",
        "HealthKit is an on-device framework; there is **no REST endpoint** and no Postman request. Test on a "
        "physical iPhone with the `mobile/ios` bridge: HealthKit capability, `NSHealthShareUsageDescription`, "
        "per-type read authorization, and granted, partial, denied and revoked states. Envelopes are verified by "
        "`NativeHandoffReceiver`. See PROVIDER-REGISTRATION.md.",
    ),
    Folder(
        "Android Health Connect (HC-SDK-004) native device testing",
        "On-device Jetpack API; **no REST endpoint**. Test with the `mobile/android` bridge on a physical device: "
        "manifest `android.permission.health.READ_*` permissions, permission rationale activity, "
        "`PermissionController` request contract, 30-day history limit without `READ_HEALTH_DATA_HISTORY`, "
        "change-token expiry.",
    ),
    Folder(
        "Samsung Health Data SDK (HC-SDK-010) native device testing",
        "On-device SDK; **no REST endpoint**. Physical Galaxy device only (no emulator). Developer mode allows "
        "read-only testing and is not partner approval. Partner registration (package name plus release SHA-256) is "
        "required for distribution. Never request the write-access code. The SDK binary is never redistributed here.",
    ),
    Folder(
        "FIT import (HC-SDK-012) licensing dependency",
        "No provider request. FIT decoding is excluded from the public SDK until Garmin answers the written FIT "
        "licence clarification (SDK-D11). Garmin Personal API activity file downloads are not used or included.",
    ),
)

COLLECTION = Collection(
    name="KORAS Provider Onboarding",
    description=(
        "Registration and connectivity templates for every outstanding provider feature (HC-SDK-001 to HC-SDK-012). "
        "Gated templates are **skipped by their pre-request script** until a recorded approval reference is set. "
        "Held and native providers are documentation only. Nothing here activates an SDK feature, and a "
        "successful request is not provider authorization or feature completion.\n\nSee CAPABILITY-MATRIX.md, "
        "PROVIDER-REGISTRATION.md, VAULT-SETUP.md and ONBOARDING-STATUS.md."
    ),
    tests=A.generic_error_model(),
    items=[GARMIN, WHOOP, POLAR, SUUNTO, *DOC_FOLDERS],
)
