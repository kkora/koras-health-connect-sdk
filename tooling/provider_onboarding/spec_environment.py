"""Non-secret environment template for the provider onboarding collections (HC-SDK-090).

Values are public configuration (documented URLs, scope strings, Postman's browser callback) or empty
placeholders. Secrets are never environment values: they are Postman Local Vault references in the collections.
Pagination cursors and gates are empty; the owner sets them locally as *current values*, which Postman does not sync.
"""

from __future__ import annotations

from postman_lib import EnvVar
from spec_google_health import SCOPES as GOOGLE_SCOPES

#: Used with "Authorize using browser". Registered on the Google development client.
PM_BROWSER_CALLBACK = "https://oauth.pstmn.io/v1/browser-callback"
#: Used by Postman's built-in window. The owner registered this one with WHOOP and Polar. A redirect URI must match the
#: registration exactly. Neither is an owned host, so neither meets the callback requirement for activation.
PM_CALLBACK = "https://oauth.pstmn.io/v1/callback"
GATE = "Empty = blocked. Set locally to APPROVAL-<reference> only after the approval is recorded."

TEMPLATE_NAME = "KORAS Provider Onboarding (template)"
PRIVATE_NAME = "KORAS Private Development"

VALUES: list[EnvVar] = [
    EnvVar("environment_label", "template", "Set to private-development in your private copy. Never production."),
    # Shared synchronization window (synthetic defaults; change locally)
    EnvVar("sync_start_time", "2026-12-01T00:00:00Z", "RFC 3339 start (inclusive) for time-filtered requests"),
    EnvVar("sync_end_time", "2026-12-08T00:00:00Z", "RFC 3339 end (exclusive); keep windows small"),
    EnvVar("sync_start_date", "2026-12-01", "Civil start date (inclusive)"),
    EnvVar("sync_end_date", "2026-12-08", "Civil end date (exclusive)"),
    EnvVar("sync_start_year", "2026", "Start date parts for dailyRollUp"),
    EnvVar("sync_start_month", "12", ""),
    EnvVar("sync_start_day", "1", ""),
    EnvVar("sync_end_year", "2026", "End date parts for dailyRollUp"),
    EnvVar("sync_end_month", "12", ""),
    EnvVar("sync_end_day", "8", ""),
    # Google Health API (HC-SDK-005)
    EnvVar("google_health_base_url", "https://health.googleapis.com", "Google Health API service endpoint"),
    EnvVar("google_health_api_version", "v4", "Stable version (v4beta has extra data types)"),
    EnvVar("google_oauth_auth_url", "https://accounts.google.com/o/oauth2/v2/auth", "Google authorization endpoint"),
    EnvVar("google_oauth_token_url", "https://oauth2.googleapis.com/token", "Google token endpoint"),
    EnvVar("google_oauth_revoke_url", "https://oauth2.googleapis.com/revoke", "Google revocation endpoint"),
    EnvVar(
        "google_health_redirect_uri", PM_BROWSER_CALLBACK, "Postman browser callback; register it on the dev client"
    ),
    EnvVar("google_health_scopes", GOOGLE_SCOPES, "The four approved read-only scopes (full URIs)"),
    EnvVar("google_page_size", "100", "pageSize for list calls (exercise and sleep are capped at 25)"),
    EnvVar("google_data_source_family", "users/me/dataSourceFamilies/all-sources", "dataSourceFamily filter"),
    EnvVar("google_next_page_token", "", "Set by list requests (local current value)"),
    # Garmin business (HC-SDK-001)
    EnvVar("garmin_business_activation_approval_ref", "", GATE),
    EnvVar("garmin_business_base_url", "https://apis.garmin.com", "Garmin business API host"),
    EnvVar("garmin_business_oauth_auth_url", "https://connect.garmin.com/oauth2Confirm", "OAuth2 PKCE authorize"),
    EnvVar(
        "garmin_business_oauth_token_url",
        "https://connectapi.garmin.com/di-oauth2-service/oauth/token",
        "OAuth2 token endpoint (Garmin OAuth2PKCE.pdf)",
    ),
    EnvVar("garmin_business_redirect_uri", "", "Your registered callback (owned HTTPS host or Postman callback)"),
    EnvVar("garmin_business_scopes", "", "Leave empty unless Garmin's issued reference names scopes"),
    # WHOOP (HC-SDK-006)
    EnvVar("whoop_activation_approval_ref", "", GATE),
    EnvVar("whoop_base_url", "https://api.prod.whoop.com/developer", "WHOOP API base"),
    EnvVar("whoop_oauth_auth_url", "https://api.prod.whoop.com/oauth/oauth2/auth", "WHOOP authorize"),
    EnvVar("whoop_oauth_token_url", "https://api.prod.whoop.com/oauth/oauth2/token", "WHOOP token"),
    EnvVar("whoop_redirect_uri", PM_CALLBACK, "Postman callback; must match the WHOOP app exactly"),
    EnvVar(
        "whoop_scopes",
        "read:profile read:body_measurement read:cycles read:recovery read:sleep read:workout offline",
        "Read-only scopes; offline yields a refresh token",
    ),
    EnvVar("whoop_page_limit", "25", "Collection limit (max 25)"),
    EnvVar("whoop_next_token", "", "Set by collection requests (local current value)"),
    # Polar (HC-SDK-008)
    EnvVar("polar_activation_approval_ref", "", GATE),
    EnvVar("polar_base_url", "https://www.polaraccesslink.com", "AccessLink base"),
    EnvVar("polar_oauth_auth_url", "https://flow.polar.com/oauth2/authorization", "Polar authorize"),
    EnvVar("polar_oauth_token_url", "https://polarremote.com/v2/oauth2/token", "Polar token (HTTP Basic client auth)"),
    EnvVar("polar_redirect_uri", PM_CALLBACK, "Postman callback; must match the AccessLink client exactly"),
    EnvVar("polar_scopes", "accesslink.read_all", "AccessLink read scope"),
    # Suunto (HC-SDK-011)
    EnvVar("suunto_activation_approval_ref", "", GATE),
    EnvVar("suunto_base_url", "https://cloudapi.suunto.com", "Suunto API host"),
    EnvVar("suunto_oauth_auth_url", "https://cloudapi-oauth.suunto.com/oauth/authorize", "Suunto authorize"),
    EnvVar("suunto_oauth_token_url", "https://cloudapi-oauth.suunto.com/oauth/token", "Suunto token"),
    EnvVar("suunto_redirect_uri", "", "Callback registered in the API Zone subscription"),
    EnvVar("suunto_scopes", "", "As issued by Suunto"),
]
