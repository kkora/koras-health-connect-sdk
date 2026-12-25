# Privacy Policy — KORAS Health Connect Dev and the KORAS Health Connect SDK

> **Draft: not yet in effect.** This policy is pending owner verification. Items marked
> **[Owner to provide — O-nn]** must be completed and every statement confirmed by Koras Technologies LLC
> before this policy takes effect. The open items are listed in the
> [privacy compliance checklist](privacy-compliance-checklist.md). Until the effective date below is filled
> in, this document describes intended practice and must not be relied on as a published policy.

| | |
|---|---|
| Company | Koras Technologies LLC |
| Application | KORAS Health Connect Dev |
| Software | KORAS Health Connect SDK (open source, Apache-2.0) |
| Policy version | 0.1 (draft) |
| Draft date | 2026-12-25 |
| Effective date | **[Owner to provide — O-01: effective date, set on publication]** |

## Privacy at a glance

- KORAS Health Connect Dev is a **testing tool**, not a public app. Only people who are personally invited and
  who agree can connect an account.
- You choose what to share on your provider's own sign-in and consent screen. We ask for **read-only** access
  to the minimum data needed for a test.
- We **never sell** your data, use it for advertising, or give it to data brokers.
- We **do not** use your data for artificial intelligence (AI), including training models or putting it into
  AI assistants.
- We keep data only for the test, then delete it. You can disconnect at any time and ask us to delete
  everything.
- The open-source SDK is software that other developers run themselves. It sends nothing to us.

**Terms used in this policy.** *Provider*: the company whose device or app holds your data (for example a
wearable maker). *OAuth*: the standard sign-in method that lets you grant an app limited access to your
provider account without sharing your password. *Token*: the digital key a provider issues after you grant
access; an *access token* is short-lived and a *refresh token* renews it. *Scope*: one specific permission,
such as "read sleep data". *API client*: the developer tool used to send test requests. *MCP (Model Context
Protocol)*: a standard way of connecting AI assistants to data sources.

## 1. Who we are

Koras Technologies LLC ("**Koras**", "**we**", "**us**") develops the **KORAS Health Connect SDK**, an
independent open-source software library for importing and normalizing health and fitness data, and
operates **KORAS Health Connect Dev**, a development application used to register with health and fitness
data providers, complete their OAuth consent flows and test authorized integrations during development.

Koras is not affiliated with, endorsed by or a partner of any data provider named in this policy unless a
provider has confirmed so in writing. Provider names identify interoperability targets only.

Registered business address: **[Owner to provide — O-02: business address for public notices; do not use a
residential address unless legally required]**.

## 2. What this policy covers, and what it does not

Different rules apply depending on how you meet our software. Please read the row that applies to you.

| What | Who handles the data | Does Koras receive your data? | Which policy applies |
|---|---|---|---|
| **The SDK** running in a developer's own environment | The developer who installs it | **No.** The SDK is a library. It has no Koras server, no telemetry sent to Koras, and no network access unless the developer enables it. | The developer's own privacy policy |
| **KORAS Health Connect Dev**, operated by Koras | Koras | **Yes**, but only for people who explicitly authorize it (see section 3) | **This policy** |
| **Independent applications** built with the SDK by others | Their own operators | **No** | That application's privacy policy |
| **A future KORAS Health Connect enterprise service** | Not yet operating | Not applicable today | A separate, product-specific privacy policy that will be published **before** that service launches. This policy does not cover it. |

The SDK provides privacy and security building blocks (consent checks, data classification, retention and
deletion workflows, audit hooks). **Using the SDK does not by itself make any application compliant with any
law or provider agreement.** Each operator remains responsible for its own compliance.

## 3. Current development status

KORAS Health Connect Dev is a **pre-release development application**. It is not a consumer product, is not
offered to the public, and is not available for sign-up. Today:

- it is used by Koras personnel and, only where a provider allows it, by a small number of individually
  invited testers who have agreed to take part. Koras personnel may also test with their **own** accounts
  using personal-use developer access that some providers offer to individuals; that access is never used for
  anyone else's data or for commercial purposes;
- it connects only to providers that have granted Koras development access, and only within the limits of
  that access. Provider access is recorded in the
  [provider onboarding tracker](../guide/provider-onboarding/provider-onboarding-tracker.md);
- it has **no hosted server, database or mobile app** operated by Koras. Requests are made from the owner's
  development workstation using an API client (see section 7);
- some providers do not permit development access to be used for anything other than testing. We follow the
  stricter rule.

Registering a development application with a provider is **not** approval for commercial use, production
use or redistribution of data, and we do not treat it as such.

## 4. Information we collect

We collect only what is needed to test an integration you have authorized. Depending on the provider and the
permissions ("scopes") you approve, this may include:

| Category | Examples | Notes |
|---|---|---|
| Account and profile | Provider user identifier, name or display name, email if the provider returns it, height, weight, birth date or age range, sex where the provider supplies it | Requested only when a test needs it |
| Activity and exercise | Workouts, sport type, duration, distance, steps, calories, pace, speed, elevation | |
| Heart and cardiovascular | Heart rate, resting heart rate, heart-rate variability, VO2 max estimates | Health data |
| Sleep and recovery | Sleep stages and duration, recovery, readiness or strain scores produced by the provider | Health data |
| Body measurements | Weight, body composition | Health data |
| Location | GPS routes or start locations attached to workouts | **Not requested by default.** Only if a specific test needs it and the provider permits it |
| Technical data | OAuth access and refresh tokens, granted scopes, token expiry, request timestamps, provider error codes | Needed to make authorized requests |

We do **not** request data categories beyond what a test requires, even when a provider offers broader
permissions. We do not collect payment information, contacts, messages, photos or microphone data. We do not
use cookies or analytics trackers, because the development application has no website or user interface of
its own.

## 5. How and why we use information

We use information only to:

1. complete and verify a provider's OAuth authorization flow;
2. test that provider requests work and that the SDK correctly reads, converts and validates the data types
   a provider documents;
3. diagnose integration errors, such as expired tokens, rate limits or malformed responses;
4. demonstrate to a provider, when it asks, that our integration works as described in our application.

We do **not** use information to:

- sell, rent or trade it;
- serve, target or measure advertising;
- build marketing or user profiles;
- make decisions about insurance, credit, employment, housing or eligibility for any service;
- provide medical diagnosis, treatment or advice;
- create test fixtures, examples or documentation. All examples in the public SDK repository are synthetic
  (fabricated) data.

## 6. Authorization and consent

- **You decide.** We access a provider account only after you sign in to that provider and approve the
  requested permissions on the provider's own consent screen. We never ask for your provider password.
- **Minimum scopes.** We request read-only permissions for the specific data types under test, and we do not
  request write or delete permissions. A one-time registration call that a provider itself requires before
  data can be read (for example, registering a user with the provider's API) is made only after that
  provider has approved our access.
- **Separate consent for anything new.** We will not use your data for a new purpose, or share it with a new
  recipient, without asking you first.
- **Testers.** No one other than Koras personnel will be invited until a written tester notice exists. If
  you are an invited tester, we will tell you in writing, before you connect, which provider, which data types
  and which test period apply, and we will record your agreement.
- **People see the test data.** Testing means a Koras developer looks at the responses a provider returns, to
  check they are correct. Before you connect, we will ask you to agree to this specifically. Where a provider's
  rules (such as Google's Limited Use requirements) allow human viewing only with your agreement, we will not
  view your data without it. When Koras personnel test with their own accounts, they view only their own
  data.

## 7. Credentials, tokens and storage

- OAuth client secrets and provider tokens are kept only on the owner's development workstation, in the API
  client's local vault or local (unsynchronized) settings, on a disk protected by full-disk encryption
  (section 8). They are never committed to source control or shared with other people, and we keep
  cloud synchronization and token sharing turned off.
- Access tokens are short-lived where the provider supports it. Refresh tokens are used only to renew access
  for an active test.
- Provider responses viewed during testing may remain in the API client's local request history on that
  workstation until they are deleted (see section 9).
- We do not copy provider data into the public SDK repository, issue trackers, chat tools, tickets or
  public logs.
- The SDK itself writes no logs, keeps token values out of its error messages, and masks common credential,
  email and coordinate patterns as an extra safeguard.

Tools used to hold these items: **[Owner to provide — O-03: confirm the API client (e.g. Postman desktop) and
secret store actually used, and whether any cloud sync or workspace sharing is enabled]**.

## 8. Security

We use reasonable administrative, technical and physical safeguards appropriate to a development
environment, including:

- encrypted HTTPS (TLS) for every provider request;
- multi-factor authentication on the accounts that manage provider developer applications
  **[Owner to provide — O-04: confirm MFA is enabled on every provider developer account and the company email]**;
- full-disk encryption on the development workstation **[Owner to provide — O-05: confirm]**;
- access limited to Koras personnel who need it;
- read-only access by default, with no bulk downloads.

No system is perfectly secure. If we learn of a security incident affecting your information, we will notify
you and, where a provider agreement or the law requires it, the provider and the relevant authorities,
within the time those rules require.

## 9. How long we keep information

Because KORAS Health Connect Dev is used only for testing, we keep information for as short a time as
possible:

- **Provider data viewed during a test** is deleted from the workstation's request history and any local
  files at the end of the test session, and in any case within
  **[Owner to provide — O-06: maximum retention period]**, unless a shorter period is required by the
  provider (see [provider privacy requirements](provider-privacy-requirements.md)).
- **Tokens** are deleted when a test ends, when we receive your deletion request, or when we notice that you
  revoked access at the provider, whichever comes first. We do not receive automatic notifications of
  revocation, so in that case deletion happens at the latest at the end of the test session.
- **If a provider ends our access**, or we delete our development application, we stop all requests and delete
  everything we hold from that provider immediately.
- **Records of your requests to us** (for example, that you asked for deletion on a given date) are kept
  without health data for as long as needed to show we handled the request
  **[Owner to provide — O-07: period]**.

Where a provider sets a shorter limit, the shorter limit applies. Details are in our
[data retention and deletion procedure](data-retention-and-deletion.md).

## 10. Revoking access and withdrawing consent

You can withdraw your consent at any time, in either of these ways:

1. **At the provider.** Remove "KORAS Health Connect Dev" from the connected or authorized apps in your
   provider account settings. The provider then stops accepting our access. A token already issued may keep
   working until it expires (usually within hours) unless the provider cancels it sooner.
2. **By contacting us** (section 16). We will stop accessing your account, revoke our tokens through the
   provider's revocation endpoint where one exists, and delete the data we hold about you as described in
   section 9.

Withdrawing consent does not affect the lawfulness of processing before withdrawal. If you delete or
deactivate your provider account, our tokens stop working; we then delete any remaining data about you as
described in section 9.

## 11. Your access, correction and deletion requests

You can ask us to:

- tell you whether we hold any information about you and give you a copy, in a commonly used electronic
  format where you ask for one;
- correct information that is inaccurate (for data that originates from a provider, the correction usually
  needs to be made at the provider, and we will refresh or delete our copy);
- delete your information;
- stop processing your information.

We will confirm receipt and respond within the period applicable law sets, and in any case within
**[Owner to provide — O-08: response target, e.g. 30 days]**. We may need to verify your identity before
acting on a request. We will not discriminate against you for exercising your rights.

## 12. Sharing and service providers

**We do not sell or rent your health data, and we do not share it for advertising.** We do not disclose it
to data brokers, advertisers, insurers or employers.

We disclose information only:

- **to the provider you connected**, as part of the authorized request (for example, sending a token back to
  that provider);
- **to service providers that host our development tools**, only to the extent the tool requires and under
  their terms: **[Owner to provide — O-09: list of service providers that could receive personal data, for
  example the API client vendor if any synchronization is enabled, the company email provider for privacy
  requests, and the secret store. Write "none" where nothing leaves the workstation]**;
- **if required by law**, such as a valid court order, after checking that the request is lawful and
  limiting the disclosure to what is required. Where permitted, we will tell you first;
- **in a business transfer**, only if the recipient agrees to this policy's restrictions, and after notice to
  you and to any provider whose terms require it.

We never redistribute provider data or provide access to a provider's API to anyone else.

**Google user data.** KORAS Health Connect Dev's use and transfer of information received from Google APIs
will adhere to the Google API Services User Data Policy and the Google Health API Developer and User Data
Policy, including the Limited Use requirements.

## 13. Artificial intelligence, machine learning and MCP

- We **do not** use data obtained through KORAS Health Connect Dev to train, fine-tune or evaluate any
  artificial intelligence or machine learning model.
- We **do not** send that data to large language models, AI assistants, chat tools or Model Context Protocol
  (MCP) servers, including for analysis or summarization.
- Some providers prohibit AI uses of their data, and others require extra notice and consent. We apply the
  strictest of these rules to every provider, even where a particular provider is silent.
- The SDK has no AI or MCP dependency. Its AI-disclosure gate denies AI use by default. Any future AI feature
  in a separate product would require that provider's written permission, your separate and explicit consent,
  and an updated privacy policy before it is turned on.

## 14. Providers on hold

Koras has placed **Strava** and **Oura** integrations on policy hold because their terms restrict the uses
this SDK is designed to support. KORAS Health Connect Dev does not connect to Strava or Oura, and you should
not be asked to authorize it for either.

## 15. Children

KORAS Health Connect Dev is not directed to children. We do not knowingly collect information from anyone
under 18. Invited testers must be adults. If you believe a child has authorized access, contact us and we will
delete the information.

## 16. Contact us

Privacy questions and requests: **[Owner to provide — O-10: dedicated privacy contact email on a
company-controlled domain]**.

Please do **not** post personal or health information in public GitHub issues. For security vulnerabilities
in the SDK, use the private process in [SECURITY.md](../../SECURITY.md).

## 17. Your regional privacy rights

The rights in section 11 are available to everyone. Depending on where you live, you may have additional
rights:

- **European Economic Area, United Kingdom and Switzerland.** Our lawful basis for processing health data is
  your explicit consent, which you can withdraw at any time. You may also have rights to data portability, to
  restrict or object to processing, and to complain to your local data protection authority.
  **[Owner to provide — O-11: whether an EU/UK representative is required, and the contact if so]**.
- **California and other U.S. states with consumer privacy laws.** You may have rights to know, access,
  correct and delete personal information, and to opt out of its sale or sharing and of the use of sensitive
  personal information beyond what is needed. **We do not sell or share personal information** as those laws
  define it, and we do not use sensitive personal information to infer characteristics about you.
- **Washington, Nevada, Connecticut and other states with consumer health data laws.** Health and fitness
  data from wearables may be "consumer health data". We collect it only with your consent, for the purposes in
  section 5, and do not sell it. You may request access to it, a list of the third parties it was shared with,
  and its deletion, using the contact in section 16.
  **[Owner to provide — O-12: legal review of whether a separate consumer health data privacy policy page is
  required]**.

To appeal a decision we make about your request, reply to our response and ask for an appeal. If we deny your
appeal, you may contact your state attorney general or data protection authority.

This policy does not claim certification or compliance under HIPAA, GDPR, CCPA/CPRA, SOC 2, ISO 27001 or any
other framework. KORAS Health Connect Dev is not a healthcare service.

## 18. International transfers

Koras is based in **[Owner to provide — O-13: country and state of the company and of where data is
processed]**. Providers may store your data in other countries under their own policies. If we transfer
personal data from the EEA, UK or Switzerland, we will use a lawful transfer mechanism, such as the
European Commission's standard contractual clauses, where one is required.

## 19. Changes to this policy

We will update this policy when our practices change, before any new data use, and before any production or
commercial release. Material changes will be shown at the top of this page and in the version history
below, and invited testers will be told directly before the change applies. The version history below records every change.

## 20. Version history

| Version | Date | Change |
|---|---|---|
| 0.1 (draft) | 2026-12-25 | First draft for owner verification. Not in effect. |

---

Related documents: [data handling policy](data-handling-policy.md) ·
[data retention and deletion](data-retention-and-deletion.md) ·
[provider privacy requirements](provider-privacy-requirements.md) ·
[privacy compliance checklist](privacy-compliance-checklist.md)
