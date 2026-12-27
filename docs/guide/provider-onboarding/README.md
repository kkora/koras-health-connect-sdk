# Provider onboarding

This folder is for the owner-led onboarding of the 12 SDK features that are still outstanding:

- the 11 provider integrations, HC-SDK-001 to HC-SDK-011;
- FIT import, HC-SDK-012.

It explains what has to happen outside the codebase (accounts, applications, approvals, credentials) before any
implementation work starts. It also says how each step is recorded.

> **Nothing in this folder activates anything.** Creating an account, receiving credentials, or completing a
> checklist does not unblock a feature. A feature changes status only when the provider's rights,
> permissions and technical prerequisites have been verified and recorded, and the implementation, tests and
> review have passed. Formal acceptance remains the owner's decision.

## Documents

| Document | Purpose |
|---|---|
| [Provider account & API setup guide (PDF)](KORAS-Health-Connect-SDK-Provider-Account-and-API-Setup-Guide.pdf) | Step-by-step portal guide for each provider (public edition 1.1, 2026-12-24). Rendered from [setup-guide.html](setup-guide.html) with `python tooling/render_onboarding_guide.py`. |
| [provider-onboarding-tracker.md](provider-onboarding-tracker.md) | Status of each outstanding feature: prerequisites, owner actions, approvals, technical dependencies, acceptance criteria, risks |
| [credential-requirements.md](credential-requirements.md) | Credential types, scopes, SDK configuration placeholders and secure storage rules |
| [provider-activation-checklist.md](provider-activation-checklist.md) | Technical, security, compliance and acceptance gates a feature must pass before it changes status |
| [postman/](postman/IMPORT-GUIDE.md) | Postman onboarding package: import guide, Local Vault setup, registration walkthrough, capability matrix and five-dimension status tracker. Collections are generated into `samples/provider_onboarding/postman/` by `python tooling/provider_onboarding/build_package.py`. |

Related records:

- [provider compliance matrix](../../implementation/provider-compliance-matrix.md) (terms review per provider);
- [FIT licensing review](../../implementation/fit-licensing.md);
- [known limitations](../../implementation/known-limitations.md);
- [privacy policy](../../legal/privacy-policy.md) (draft, pending publication) and
  [provider privacy requirements](../../legal/provider-privacy-requirements.md). Use the proposed policy URL in
  provider forms only after the policy is published; see the
  [privacy compliance checklist](../../legal/privacy-compliance-checklist.md);
- [feature register](../../implementation/feature-register.md) (generated from executed tests).

## Correction notice (owner edition 1.0 → public edition 1.1)

The owner's original guide (edition 1.0) was written before the FIT licensing decision. The public PDF in this
folder is edition 1.1. It applies the corrections below and removes statements about the private service's
product roadmap. It keeps every instruction to disclose the actual use truthfully to providers. If any copy of
edition 1.0 differs from the list below, the list wins.

- **Baseline.** The PDF says "84 of 95 features implemented locally; 842 tests". The current baseline,
  generated from executed tests on `develop`, is:

  | Status | Count | Features |
  |---|---:|---|
  | Implemented locally (COMPLETE_LOCAL) | 83 | HC-SDK-013 to HC-SDK-095 |
  | Blocked by provider or platform permission, or FIT licensing | 9 | 001, 003, 004, 005, 006, 008, 009, 011, 012 |
  | Blocked until tested on a physical device and approved by the platform | 1 | 010 |
  | Policy hold | 2 | 002 Strava, 007 Oura |

  All 95 feature IDs are preserved. Current test counts are in the
  [test inventory](../../implementation/test-inventory.md).
- **HC-SDK-012 (FIT import) is now blocked.** Garmin's FIT Protocol License Agreement does not clearly permit
  public redistribution of a FIT implementation, so FIT decoding is excluded from the public SDK, and FIT files
  are refused with `HC-VAL-003` (`fit_licence_pending`). Edition 1.0 listed eleven outstanding features; there
  are **twelve**. **Decision recorded (2026-12-24):** Koras Technologies LLC will ask Garmin for written
  clarification on public redistribution of an independent FIT decoder. FIT stays blocked until a written answer
  is recorded. See the tracker and [fit-licensing.md](../../implementation/fit-licensing.md).
- **Garmin (page 3).** The FIT licence question (owner decision SDK-D11) is raised with Garmin, for example in
  the business-program application. Edition 1.1 covers it on the Garmin page.
- **Point-in-time facts.** Fees, user limits and agreement dates in the PDF were checked on 2026-12-24 from
  public pages and may change. Confirm them in the provider's portal before relying on them.

## Architecture boundary

- **Public SDK (this repository):** provider-neutral interfaces, configuration objects, synthetic fixtures,
  contracts and denial behaviour. It never contains KORAS application credentials, customer tokens,
  provider correspondence or real health data.
- **Private KORAS Health Connect enterprise SaaS:** owns the OAuth applications, client secrets,
  callbacks, user tokens, operations and user data. It consumes the SDK like any other adopter. Its
  credentials live in a private vault (for example Doppler), never in this repository.
- **MCP and AI:** the SDK stays MCP-independent. Provider terms limit every downstream disclosure. A provider's
  personal API or MCP endpoint is not a way around a hold or a missing approval.

## How the walkthrough works

1. **Owner action.** The owner follows the PDF page for one provider: creates the account, applies, waits for
   the decision and stores any credentials in the private vault.
2. **Report back.** The owner reports progress in non-secret terms: for example "Garmin application submitted
   on <date>, case <reference>". Never paste secrets, tokens or confidential provider correspondence into
   chat, issues, commits or pull requests.
3. **Tracker update.** The tracker row moves along the onboarding status vocabulary. The SDK feature status
   does **not** change at this point.
4. **Verification.** Once rights, scopes, API version and technical prerequisites are confirmed and recorded,
   the feature goes through the [activation checklist](provider-activation-checklist.md).
5. **Implementation.** Only then is the implementation prepared on its own branch, with tests, review and
   evidence. The feature register changes only through `tooling/build_registers.py`, from executed tests.

## Ordered walkthrough

Providers are ordered so that independent, quick-to-start steps come first and slow partner reviews start
early. Strava and Oura stay on hold throughout; for them only the policy review can be done.

| Order | Feature | Why at this point | First owner action (progress is in the tracker) |
|---:|---|---|---|
| 0 | All | One-time preparation (PDF page 2) | Company-controlled email with MFA, a vault (for example Doppler), a published privacy policy and terms, an owned HTTPS development callback host, and a D-U-N-S number |
| 1 | HC-SDK-012 FIT | Decision recorded: request Garmin's written clarification; unblocks a finished local implementation only if permitted | Prepare the clarification question; send it with or alongside step 2 |
| 2 | HC-SDK-001 Garmin | Business review is slow; the same contact can raise the FIT question | Submit the Garmin Connect Developer Program business application |
| 3 | HC-SDK-005 Google Health API | Self-service project setup; verification and CASA take time | Create the development Google Cloud project and OAuth consent screen (Testing) |
| 4 | HC-SDK-009 COROS | Partner eligibility review | Submit the COROS API application, stating actual company maturity |
| 5 | HC-SDK-011 Suunto | Partner application | Apply through Suunto API Zone for development access |
| 6 | HC-SDK-006 WHOOP | Self-service app plus terms review | Register a development app; review the API terms (AI and ML limits, §4.2(3)) |
| 7 | HC-SDK-008 Polar | Self-service client plus licence review | Register the AccessLink client; ask business support about distribution rights |
| 8 | HC-SDK-003 Apple HealthKit | Bridge finished; the owner's [iPhone test](../../implementation/iphone-device-test.md) passed, without an Apple Watch | Decide on the source policy; enrol Koras Technologies LLC in the Apple Developer Program |
| 9 | HC-SDK-004 Android Health Connect | Bridge finished; the owner's [phone test](../../implementation/android-device-test.md) passed | Decide on the source policy; file the [Play declaration](../../implementation/android-device-test.md#google-play-declaration) before distributing an app |
| 10 | HC-SDK-010 Samsung Health | Needs a Samsung device and partner registration | Samsung Account plus a supported Galaxy device; review the Data SDK licence |
| — | HC-SDK-002 Strava | **Policy hold** | Policy and legal review only (PDF page 12); no account or app |
| — | HC-SDK-007 Oura | **Policy hold** | Policy and legal review only (PDF page 13); no account or app |

**The owner's first action is step 0, one-time preparation:** secure the company identity and the private
vault, publish a real privacy policy and terms, and obtain an owned HTTPS development callback host. Every
provider application asks for these. The FIT clarification question (step 1) can be drafted at the same time.
