# Postman Local Vault setup

The onboarding collections never contain a secret. They use **Postman Local Vault references** such as
`{{vault:google-health-client-secret}}`, and Postman resolves them on this machine only. Local Vault secrets are
never synced to the Postman cloud.

> You create and populate the vault yourself. Nothing in this package exports, imports or pre-fills a vault
> secret. Never paste a secret into an environment, a collection, a script, chat, an issue or a commit.

## Rules

1. **Create only what you are entitled to use now.** Add a provider's secrets only after its registration or
   approval step in [PROVIDER-REGISTRATION.md](PROVIDER-REGISTRATION.md). Unused names stay absent.
2. **Allowed domains.** For every secret, set *Allowed domains* to the hosts in the table. Postman then refuses
   to send it to any other host.
3. **Tokens stay local.**
   - OAuth access and refresh tokens live in Postman's OAuth 2.0 token store. Leave **Share token** off and
     never sync tokens.
   - The Garmin Personal access token is kept as an environment **current value**, which is never synced. Do not
     persist it.
   - The optional `google-health-refresh-token` vault entry exists only for the manual refresh and revoke
     requests. Delete it after the test.
4. **Scripts do not read the vault.** The collections reference vault secrets in request fields only, so you do
   not need to turn on *Allow Vault secrets in scripts*. Leave it off.
5. **Separate environments.** These are development credentials. Production credentials belong to the private
   KORAS service vault (for example Doppler), never to Postman.
6. **Leaks.** If a secret appears anywhere outside the vault, revoke or rotate it at the provider first, then
   record the incident privately.

## Secret inventory

| Vault secret name | Provider (feature) | Credential type | Where to obtain it | Where it is used | Expiration and rotation | Revocation | Allowed domains |
|---|---|---|---|---|---|---|---|
| `google-health-client-id` | Google Health API (HC-SDK-005) | OAuth 2.0 client ID (identifier; kept private) | Google Cloud Console > Google Auth Platform > Clients > your Web application client | Google collection Authorization (OAuth 2.0 helper); manual refresh request | Does not expire. Replace if the client is recreated. | Delete the OAuth client in Google Auth Platform > Clients | `accounts.google.com`, `oauth2.googleapis.com` |
| `google-health-client-secret` | Google Health API (HC-SDK-005) | OAuth 2.0 client secret | Same client page (shown at creation; you can add a new secret) | Same as above | Rotate at least every 90 days and on any suspicion: add a new secret, update the vault, then disable and delete the old one | Disable or delete the secret on the client page | `oauth2.googleapis.com` |
| `google-health-refresh-token` (optional) | Google Health API (HC-SDK-005) | OAuth 2.0 refresh token | Postman *Manage tokens* > token details, after **Get New Access Token** | *03 Token refresh* and *04 Token revocation* requests only | **7 days** while the app is External + Testing; also invalidated by revocation or by the 100-token-per-account limit | Run *04 Token revocation*, or remove access at myaccount.google.com/permissions; then delete the vault entry | `oauth2.googleapis.com` |
| `garmin-personal-api-key` | Garmin Connect Personal API (private, noncommercial; **not** HC-SDK-001) | Personal API key | Garmin Connect (web) > Settings > Personal API Key > Create Key (shown once) | PRIVATE Garmin collection: key-to-token exchange (`Authorization: ApiKey ...`) | You choose 30, 90 or 180 days, or 1 year. Garmin emails a reminder about a week before expiry. Create a new key before expiry. | Delete the key on the same Garmin Connect page. The key and every token issued from it stop working. | `personal.connectapi.garmin.com` |
| `garmin-business-client-id` | Garmin Connect Developer Program (HC-SDK-001) | OAuth 2.0 client ID | Garmin Developer Portal, **after business approval** | Onboarding collection, Garmin folder (gated) | As issued | Remove the app in the Developer Portal | `connect.garmin.com`, `connectapi.garmin.com` |
| `garmin-business-client-secret` | Garmin (HC-SDK-001) | OAuth 2.0 client secret | Garmin Developer Portal, after approval | Same | Rotate as the portal allows and on suspicion | Regenerate or remove in the portal | `connectapi.garmin.com` |
| `whoop-client-id` | WHOOP (HC-SDK-006) | OAuth 2.0 client ID | developer-dashboard.whoop.com > your app | Onboarding collection, WHOOP folder (gated) | As issued | Delete the app in the dashboard | `api.prod.whoop.com` |
| `whoop-client-secret` | WHOOP (HC-SDK-006) | OAuth 2.0 client secret (also the webhook HMAC key) | Same | Same | Rotate on suspicion. Webhook verification uses the same secret, so rotate both together. | Regenerate or delete in the dashboard | `api.prod.whoop.com` |
| `polar-client-id` | Polar AccessLink (HC-SDK-008) | OAuth 2.0 client ID | admin.polaraccesslink.com > your client | Onboarding collection, Polar folder (gated) | As issued | Delete the client in the admin portal | `flow.polar.com`, `polarremote.com` |
| `polar-client-secret` | Polar AccessLink (HC-SDK-008) | OAuth 2.0 client secret (HTTP Basic at the token endpoint) | Same | Same | Rotate on suspicion. **User tokens do not expire**, so delete them on member request. | Regenerate or delete in the admin portal; deregister users | `polarremote.com` |
| `suunto-client-id` | Suunto (HC-SDK-011) | OAuth 2.0 client ID | apizone.suunto.com > profile > subscription OAuth settings, **after partner acceptance** | Onboarding collection, Suunto folder (gated) | As issued | Remove the OAuth settings or the subscription | `cloudapi-oauth.suunto.com` |
| `suunto-client-secret` | Suunto (HC-SDK-011) | OAuth 2.0 client secret | Same | Same | Rotate on suspicion | Same | `cloudapi-oauth.suunto.com` |
| `suunto-subscription-key-primary` | Suunto (HC-SDK-011) | API subscription key (`Ocp-Apim-Subscription-Key`) | API Zone profile > Your subscriptions > Development subscription | Suunto *Workouts* request header | Rotate by switching to the secondary key, then regenerating the primary | Regenerate in API Zone | `cloudapi.suunto.com` |
| `suunto-subscription-key-secondary` | Suunto (HC-SDK-011) | API subscription key (rotation only) | Same | Not referenced by any request; for rotation only | Same | Regenerate in API Zone | `cloudapi.suunto.com` |
| `coros-client-id`, `coros-client-secret` (reserved) | COROS (HC-SDK-009) | Partner-issued OAuth credentials | Issued by COROS **only if** partner approval is granted | No request yet (documentation-only folder) | As issued | As COROS instructs | As issued |

**No vault secrets, by design:**

- **Strava (HC-SDK-002) and Oura (HC-SDK-007):** policy hold. Create no app, token or secret.
- **Apple HealthKit, Android Health Connect, Samsung Health (HC-SDK-003, 004, 010):** no API keys. Signing keys,
  keystores and provisioning material never go into Postman.
- **FIT (HC-SDK-012):** licence question; no credential.

## Non-secret settings

Non-secret values (base URLs, authorization and token URLs, redirect URIs, scope strings, date windows, page sizes,
pagination cursors, gates) live in the **KORAS Private Development** environment. Pagination cursors and the
Garmin Personal token are written by scripts as current values. Do not persist them.
