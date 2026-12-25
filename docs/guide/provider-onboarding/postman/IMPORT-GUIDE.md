# KORAS provider onboarding: Postman package

This package lets the owner register provider applications, keep credentials in Postman Local Vault and run
authorized provider requests **manually**. You do not need to build any request yourself.

> **Nothing in this package activates an SDK feature.** A successful Postman request is connectivity evidence
> only. It is not provider authorization, legal clearance, production readiness or formal acceptance. Feature
> status changes only through the [activation checklist](../provider-activation-checklist.md) and the generated
> feature register.

## Contents

| Path | What it is | Public repository? |
|---|---|---|
| `collections/koras-provider-onboarding.postman_collection.json` | Gated request templates (Garmin business, WHOOP, Polar, Suunto) and documentation-only folders (COROS, Strava, Oura, Apple HealthKit, Android Health Connect, Samsung Health, FIT) | Yes (sanitized) |
| `collections/koras-google-health-development.postman_collection.json` | Google Health API v4 read-only development requests (OAuth 2.0 + PKCE through the Postman browser callback) | Yes (sanitized) |
| `collections/PRIVATE-garmin-personal.postman_collection.json` | Garmin Connect Personal API: personal, noncommercial experiment | **No, private ZIP only** |
| `environments/koras-provider-onboarding.template.postman_environment.json` | Non-secret template (URLs, scopes, date window, empty gates) | Yes |
| `environments/koras-private-development.postman_environment.json` | The environment you select: template values plus the private Garmin Personal settings | **No, private ZIP only** |
| `docs/VAULT-SETUP.md` | Every Local Vault secret name, where it comes from, rotation and revocation | Yes |
| `docs/PROVIDER-REGISTRATION.md` | Step-by-step registration for every provider | Yes |
| `docs/CAPABILITY-MATRIX.md` | Which provider offers which data, and what is templated | Yes |
| `docs/ONBOARDING-STATUS.md` | Five-dimension status tracker | Yes |
| `docs/TEST-RESULTS-LOG.md` | Template for recording non-sensitive test results | Yes |
| `docs/GARMIN-PERSONAL-PRIVATE.md` | Private notes for the Garmin Personal collection | **No, private ZIP only** |
| `MANIFEST.json` | File list with SHA-256 checksums and the validation result | (generated) |

Keep the ZIP private: it contains the Garmin Personal collection. Do not upload it to a team or public workspace.

## Before you start: Postman settings

1. Work in a **personal, private workspace**, not a team or public workspace.
2. **Settings > General:** turn off *Automatically persist variable values*. Tokens and cursors must stay in
   **current values**, which Postman keeps on this machine and does not sync.
3. **OAuth 2.0 tokens:** leave **Share token** off and never use *Sync token*. Delete tokens you no longer need
   from *Manage tokens*.
4. Do not save responses as examples, and clear request history after a test session. Never export a
   collection or environment that contains a current value.

## Import and run, in this order

### 1. Import collections

Postman > **Import** > select the three files in `collections/`. You should see:

- **KORAS Provider Onboarding**
- **KORAS Google Health Development**
- **PRIVATE Garmin Connect Personal API (noncommercial)**

### 2. Import environments

**Import** > select both files in `environments/`. The template is for reference only. Do not edit it.

### 3. Select the private development environment

In the environment selector (top right), choose **KORAS Private Development**. Check that
`environment_label` is `private-development`. Adjust the synchronization window (`sync_start_time`,
`sync_end_time`, `sync_start_date`, `sync_end_date` and the date parts) to a **small** recent window.
Leave every `*_activation_approval_ref` empty.

### 4. Populate Postman Local Vault

Open **Vault** (bottom bar) > unlock or create the Local Vault. Add **only** the secrets for providers you are
registered with, using the exact names in [VAULT-SETUP.md](VAULT-SETUP.md). For example:

- now: `google-health-client-id`, `google-health-client-secret`, `garmin-personal-api-key`;
- after approval only: `whoop-client-id`, `polar-client-secret`, and so on.

For each secret set **Allowed domains** to the provider's hosts (listed in VAULT-SETUP.md), so Postman refuses to
send it anywhere else.

### 5. Register each provider application

Follow [PROVIDER-REGISTRATION.md](PROVIDER-REGISTRATION.md) in its recommended order. For every OAuth provider,
the redirect URI in the environment must match the registered one exactly. See the callback table in
[PROVIDER-REGISTRATION.md](PROVIDER-REGISTRATION.md). Record progress in [ONBOARDING-STATUS.md](ONBOARDING-STATUS.md).

### 6. Run authorized requests manually

Send requests **one at a time**, top to bottom within a folder. Do not use the Collection Runner, monitors or
scheduled runs against live providers.

- **Google Health:** collection **Authorization** tab > **Get New Access Token** > sign in as the test user >
  **Use Token**. Then run folders 05 to 21. Refresh tokens expire after **7 days** in Testing mode.
- **Garmin Personal:** run *01 Authentication / Exchange personal API key for access token* first. The token
  lasts at most **24 hours**. Data requests stop with a clear message when it is missing or about to expire.
- **Gated providers** (Garmin business, WHOOP, Polar, Suunto): requests are **skipped** until you set
  `<provider>_activation_approval_ref` to `APPROVAL-<reference>` in the private environment's current value. Do
  that only after the approval in PROVIDER-REGISTRATION.md is recorded.
- **Strava and Oura** are on policy hold. **Apple HealthKit, Android Health Connect and Samsung Health** are
  tested on physical devices. None of these has a Postman request.

Each request runs generated assertions (status, content type, structure, empty results, pagination, token
expiry, 401, 403, 429). The assertions never print tokens, identifiers or health values.

### 7. Record non-sensitive test results

Copy the pass or fail counts and HTTP status classes into [TEST-RESULTS-LOG.md](TEST-RESULTS-LOG.md) (private
copy). Never record tokens, account identifiers, emails, project IDs, response bodies or health values. Update
the *Connectivity* column in ONBOARDING-STATUS.md. Do **not** change any SDK feature status.

## How this package was verified

- `python tooling/provider_onboarding/build_package.py --check`: the generated public files are current; every
  JSON file parses; every `{{variable}}` resolves to the environment, a collection variable, a script-set value
  or a Local Vault reference; methods are read-only except allow-listed token, revocation and roll-up requests;
  secrets appear only as vault references; every request has assertions; gated folders are gated; held folders
  are empty.
- `python tooling/provider_onboarding/run_mock.py`: every collection runs under Newman against a **synthetic
  loopback mock**, in three scenarios: normal (gated folders skipped), approved (gates opened with a synthetic
  reference) and rate-limited (every data call returns 429). No provider is contacted. This runs locally only;
  it is not part of hosted CI.
- `python tooling/scan_secrets.py <staging folder>`: 0 findings before the ZIP is written.
