# Credential requirements

This page lists which credentials each outstanding feature needs, where they go in the SDK's configuration,
and how they must be stored.

> **Placeholders only.** Every value on this page is a placeholder. Real client secrets, API or subscription
> keys, signing keys, tokens and provider correspondence belong in the private KORAS vault (for example
> Doppler). They never belong in this repository, in issues, pull requests, Postman exports, screenshots,
> logs or chat.

## Where credentials go in the SDK

The SDK reads no environment variables. Configuration is passed in as objects. The private SaaS (or any
adopter) loads secrets from its vault and builds these objects at runtime.

| SDK object | Field | Sensitivity | Notes |
|---|---|---|---|
| `SDKConfig` | `allow_network` | config | `False` by default. Set it to `True` only in the private service after approval. |
| `SDKConfig` | `enabled_live_providers` | config | Lists the approved source IDs. Held IDs (Strava, Oura and their families) are refused. |
| `SourcePolicy` | `status`, `approval_evidence_ref`, `live_access`, `allowed_categories`, `allowed_purposes`, `allowed_destinations`, `retention_max_age_days` | config | APPROVED requires an evidence reference, such as the provider case or approval record in the private register. |
| `OAuthProviderConfig` | `source_id`, `authorize_url`, `token_url`, `revoke_url`, `redirect_uri`, `scopes`, `use_pkce` | config | URLs must be HTTPS. `redirect_uri` must match the registered callback exactly. |
| `OAuthProviderConfig` | `client_id` | metadata | Not a secret, but kept in the private register, not in this repository. |
| `OAuthProviderConfig` | `client_secret` | **secret** | `SecretStr`. Load it from the vault at runtime; it never appears in a repr or log. |
| `CloudProviderSpec` / `EndpointSpec` | `base_url`, `endpoints`, paging and field names, `history_days` | config | Taken from the provider's approved reference. |
| `TokenStore` | vault (`SecretVault`, for example `AesGcmVault`) and its key | **secret** | Production refuses insecure vaults. User tokens are encrypted at rest and rotated with compare-and-set. |
| `WebhookVerifier` | `secret` callable, `SignatureScheme` | **secret** | The provider's webhook signing secret, fetched on demand from the vault. |
| `NativeHandoffReceiver` | `key` (≥ 32 bytes), `replay_guard`, `allowed_origins` | **secret** (key only) | The backend provisions the key for the native bridges. Use a durable shared replay guard in production. Every record is refused until its writing app is in `allowed_origins`. |

Configuration names suggested by the PDF guide or by the private service, such as environment variable names,
are private conventions, not SDK settings. Do not commit them with values.

## Per-feature credential inventory

| Feature | Credential type | Secret items (vault) | Non-secret metadata (private register) | Scopes or permissions to request | Notes |
|---|---|---|---|---|---|
| HC-SDK-001 Garmin | OAuth 2.0 (business program) | client secret; future user tokens | client ID, approved tier, APIs, delivery mode, callback | minimal Health/Activity APIs as approved | Personal API keys are not valid for the SDK |
| HC-SDK-002 Strava | — (**held**) | none | none | none | Do not create an app while the hold stands |
| HC-SDK-003 Apple HealthKit | Apple signing identity and device consent | signing private keys and certificates, provisioning profiles; handoff key | team ID, bundle ID, toolchain, consent and data-type matrix | per-type HealthKit read authorization | No API key exists |
| HC-SDK-004 Android Health Connect | App signing and device permissions | keystore and passwords; handoff key | package name, signing certificate fingerprint, SDK versions, declared data types | per-type `READ_*` permissions only | Play health-apps declaration must match |
| HC-SDK-005 Google Health API | Google OAuth 2.0 (Web application client) | client secret (delete downloaded JSON files); future tokens | project ID, client ID, redirect URIs, test users, verification and CASA status | least-privilege read scopes | No generic API key; personal Google account for end-user consent |
| HC-SDK-006 WHOOP | OAuth 2.0 | client secret; webhook secret; future tokens | app ID, redirect, scope list, API version | necessary read scopes only (for example workout, sleep, recovery if approved) | Do not use an existing user's token as a shared credential |
| HC-SDK-007 Oura | — (**held**) | none | none | none | Do not create personal access tokens |
| HC-SDK-008 Polar | AccessLink OAuth 2.0 | client secret; webhook verification secret; future tokens | client ID, API version (v3 or v4), callback | approved data only | Tokens do not expire; delete them on member request |
| HC-SDK-009 COROS | Partner-issued OAuth 2.0 | issued client secret; any issued signing material; future tokens | issued app ID, allowed scopes, callback | as approved by COROS | Only if partner approval is granted |
| HC-SDK-010 Samsung Health | App signing and partner registration | keystore; handoff key; any provider-issued secret | package name, release SHA-256 fingerprint, approved data types, partner reference | read data types only; never the write-access code | The Data SDK library is a private dependency |
| HC-SDK-011 Suunto | OAuth 2.0 plus API subscription key | primary and secondary subscription keys; client secret; future tokens | development subscription ID, client ID, callback | as approved | Separate development and production vault entries |
| HC-SDK-012 FIT | — (licence decision) | none | licence position and evidence reference | — | No credential is involved |

## Storage and handling rules

1. **Vault only.** Store every secret in the approved private vault, with MFA, least-privilege access and an
   audit trail. Use separate entries per environment (development and production) and per adopter.
2. **Reference, don't copy.** The private register and this tracker record *vault references* only, never
   values.
3. **Rotation.** Record expiry or rotation dates. For dual-key providers (Suunto), keep the secondary key for
   rotation only.
4. **Minimum scope.** Request read-only scopes and only the approved data categories. Write access, history
   access or background access only when justified and approved.
5. **No live calls to establish credentials.** No user authorization, token exchange, webhook or data request
   until provider clearance and implementation authorization are recorded.
6. **Callbacks.** Register only owned, verified HTTPS hosts. Never register example domains or placeholders.
7. **Leaks.** If a secret appears anywhere outside the vault (a commit, a log, a screenshot), revoke and
   rotate it at the provider immediately, then record the incident privately. The repository's secret scan
   (`tooling/scan_secrets.py`) runs in CI and over the built artifacts. It is a backstop, not a control.
