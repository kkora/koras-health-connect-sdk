# Data handling policy

> **Draft for owner verification (2026-12-25).** Internal operating rules that put the
> [privacy policy](privacy-policy.md) into practice. They describe what is **implemented** today separately
> from what is **planned** or **missing**. This is not a legal opinion or a certification.

## 1. Scope and roles

| Context | Data controller / operator | What this policy requires |
|---|---|---|
| SDK in a developer-controlled environment | The developer or company that runs it | Nothing reaches Koras. Section 4 lists the safeguards the SDK provides; the consumer must operate storage, keys, consent issuance, retention and deletion itself. |
| KORAS Health Connect Dev (owner-operated) | Koras Technologies LLC | Sections 5 to 9 apply in full. |
| Independent applications using the SDK | Their operators | Not covered. They need their own privacy policy and provider approvals. |
| Future KORAS Health Connect enterprise service | Koras Technologies LLC, when launched | Not covered. It requires its own product-specific privacy policy, data protection review, processor agreements and provider approvals **before** launch. |

## 2. Data classes

The SDK classifies every field (`privacy.classification`); the same classes are used for operational handling.

| Class | Examples | Default handling |
|---|---|---|
| `SECRET` | Client secrets, API keys, access and refresh tokens | Local vault or unsynchronized local settings on an encrypted disk only; never in code, docs, tickets, chat, Postman exports or logs |
| `HEALTH` | Heart rate, HRV, sleep, recovery, body measurements | Minimum scopes, read-only, deleted after the test (see retention) |
| `LOCATION` | GPS routes, start coordinates | Not requested by default; excluded by SDK projections |
| `IDENTITY` | Provider user IDs, names, emails | Not copied outside the workstation; pseudonymous references in audit records |
| `OPERATIONAL` | Timestamps, status codes, error codes, rate-limit headers | May be recorded in non-sensitive test logs |
| `ORDINARY` | Non-sensitive descriptive fields, such as a sport type label | Handled with the record it belongs to |
| `RESTRICTED_UNKNOWN` | Any unclassified field | Treated as the most restrictive class |

## 3. Non-negotiable rules

1. **Synthetic data only in the repository.** No real health data, GPS routes, tokens, credentials, account
   identifiers or provider API responses in code, tests, fixtures, docs, issues, pull requests, CI logs or
   packages (AGENTS.md).
2. **No sale, advertising, brokering or redistribution** of provider data, even with user consent where a
   provider forbids it (WHOOP §3).
3. **No AI, ML or MCP use** of provider data: no training, fine-tuning, evaluation, inference, summarization
   or context-window ingestion, and no pasting of real records into AI coding assistants or chat tools. This
   follows the strictest provider terms (Strava §5.3, Oura §4/§6(g), WHOOP §4) and applies to every provider,
   including those that only require consent and disclosure (Garmin §15.10, Apple 5.1.2(i)).
4. **Held providers stay held.** No account, app, credential or request for Strava (HC-SDK-002) or Oura
   (HC-SDK-007).
5. **Registration is not activation.** A developer app, a sandbox tier or a successful Postman request does
   not unblock a feature, change its status or permit production use
   ([activation checklist](../guide/provider-onboarding/provider-activation-checklist.md)).
6. **No credentials in open source.** Each developer or operator registers their own provider application;
   Koras credentials are never shared or embedded (WHOOP §1, §3).
7. **Read-only and bounded.** No write, delete or bulk-download requests, except a token revocation and a
   one-time user-registration call that a provider requires before reading (for example Polar
   `POST /v3/users`), made only after that provider has approved access.
8. **Human viewing needs agreement.** A tester agrees in writing, before connecting, that a Koras developer
   will view the returned data (required where Google's Limited Use rules apply).
9. **No testers before the tester notice exists** (checklist G-07).

## 4. Safeguards implemented in the SDK (verified in code and tests)

| Safeguard | Where | Status |
|---|---|---|
| Network off by default; live access needs production mode, an APPROVED source policy, `allow_network` and an explicit provider allow-list | `core/config.py`, `authentication/transport.py` | Implemented, tested |
| Held providers (Strava, Oura) refused in configuration, policy and registry | `core/config.py`, `providers/catalog.py` | Implemented, tested |
| Fail-closed consent and policy engine; decisions sealed with an HMAC bound to the request context | `privacy/engine.py`, `privacy/consent.py` | Implemented, tested |
| OAuth 2.0 authorization code with PKCE and state; HTTPS endpoints required | `authentication/oauth.py` | Implemented, tested (no live provider) |
| Tokens as `SecretStr`, stored only through a consumer-injected `SecretVault` under an HMAC-derived slot key; vaults that declare themselves plaintext or synthetic-only refused in production mode (the SDK trusts the vault's declared capabilities; it cannot verify them) | `authentication/tokens.py`, `privacy/encryption.py` | Implemented, tested |
| Optional AES-256-GCM reference vault (in-memory) | `privacy/encryption.py` | Reference only; not production storage |
| Pattern-based redaction backstop for bearer tokens, key=value secrets, JWTs, emails, coordinate pairs and long hex strings in error text (does not catch every identifier, such as numeric user IDs or names) | `core/redaction.py` | Implemented, tested |
| Telemetry off by default; allow-listed, low-cardinality attributes only | `observability/telemetry.py` | Implemented, tested |
| No use of Python `logging` or `print` in the core package | `src/koras_health_connect` | Verified by search on 2026-12-25 |
| AI disclosure gate denies by default; payloads identifier- and location-free unless policy and consent both permit; audited | `privacy/ai_disclosure.py` | Implemented, tested; denied for every source today |
| Retention evaluation, revocation with cleanup tasks, deletion with consumer receipts | `privacy/retention.py`, `privacy/revocation.py`, `privacy/deletion.py` | Implemented as coordinators; execution depends on the consumer's storage |
| Pseudonymous audit trail; a required sink failure blocks the operation | `privacy/audit.py` | Implemented with an in-memory reference sink |
| Secret scanning of the tree and built artifacts | `tooling/scan_secrets.py` | Implemented; run in CI |

**Not provided by the SDK** (consumer responsibility; see [known limitations](../implementation/known-limitations.md)
L-06, L-10): durable storage, encryption at rest in real infrastructure, key management, backups, consent
issuance UI, breach response, deletion execution in real stores, audit retention, and durable replay guards.

## 5. KORAS Health Connect Dev: actual data flow

```text
Tester (provider consent screen)
   │ authorization code (browser callback)
   ▼
Owner workstation: API client (e.g. Postman desktop)  ──HTTPS──▶  Provider API
   │  tokens: local vault / environment "current values" (not synced)
   │  responses: displayed; may remain in local request history
   ▼
Non-sensitive test log (pass/fail counts, status codes) ── may be committed (no health data)
```

- No Koras server, database, mobile app, webhook receiver or cloud storage exists for the Dev application.
- Webhooks are **not** configured for any provider.
- Postman collections in the repository contain variable placeholders and vault references only.

## 6. Operating controls for the Dev application

These controls are **required before the privacy policy takes effect**. Their completion evidence is kept
privately by the owner, not in this public repository; the checklist tracks only whether each is done.

| Control | Reference |
|---|---|
| Company-controlled email with MFA for provider accounts | Checklist O-04, O-10 |
| Full-disk encryption on the development workstation (needed for WHOOP "encrypted at rest") | Checklist O-05 |
| API client: token sharing off, no cloud sync of current values or history | Checklist O-03 |
| Clear local request history after each test session | Retention doc §4 |
| Revoke tokens and delete local data at the end of each test | Retention doc §4 |
| Incident response, including provider notification deadlines | Section 8 |
| Tester invitation notice, human-viewing agreement and consent record | Checklist G-07, G-14 |
| Privacy request intake channel | Checklist O-10 |

## 7. Access control

- Only the owner has access to provider developer consoles, client secrets and test tokens today.
- Any future person given access needs a named account, MFA, written acceptance of this policy, and removal
  of access when no longer needed. Shared logins are not allowed.

## 8. Security incident handling

1. **Contain:** revoke affected tokens at the provider, rotate client secrets, and disable the affected
   provider application if needed.
2. **Assess** what data, which users and which providers are affected. Do not copy affected data to
   investigate.
3. **Notify providers within their deadlines.** The shortest is **24 hours** (Garmin §5.1(g)–(h)); WHOOP
   requires notice within 48 hours of discovery (§2). Strava and Oura (on hold) also set 24 hours. See
   [provider privacy requirements](provider-privacy-requirements.md).
4. **Notify affected users and authorities** where the law or a provider requires it.
5. **Record** a non-sensitive incident summary and the corrective action.

## 9. Changes

Changes to data flows (for example adding a server, a database, webhooks, a new processor or any AI feature)
require, **before** the change: an updated privacy policy, an updated provider review, and owner approval.
