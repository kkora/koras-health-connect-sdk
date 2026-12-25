# Data retention and deletion

> **Draft for owner verification (2026-12-25).** Procedures for KORAS Health Connect Dev and the SDK
> mechanisms that support them. Periods marked **[Owner to provide]** are not yet decided; no retention
> period is assumed. This document is not a legal opinion.

## 1. Principles

- Keep provider data only for the duration of the test it was retrieved for.
- Where a provider sets a shorter limit, the shorter limit wins. Where providers differ, the Dev application
  applies the strictest applicable rule to that provider's data.
- Deletion covers every copy on the workstation: API client history, exported files, screenshots and notes.
- Records that a request was handled are kept **without** health data.

## 2. Retention schedule (Dev application)

| Data | Retention | Basis |
|---|---|---|
| Provider responses viewed in the API client | Until the end of the test session; maximum **[Owner to provide — O-06]** | Privacy policy §9 |
| WHOOP data | No permanent copies; no longer than the response cache headers permit; delete immediately when access ends | WHOOP terms §4, §7 |
| Polar data and tokens | Delete tokens when a member's access ends; delete all data on termination | Polar agreement §3.3, §8.4 |
| Google Health API data | Per Google API Services User Data Policy and Limited Use; delete on revocation or request | Google policy (see provider requirements) |
| OAuth access and refresh tokens | Until revocation, end of the test, or a deletion request, whichever comes first | Privacy policy §7, §10 |
| Client secrets | While the provider application exists; rotated on suspected exposure | Data handling policy §8 |
| Non-sensitive test results (pass/fail counts, status codes, dates) | Kept in the repository history | Contain no personal data |
| Privacy-request records (date, request type, outcome; no health data) | **[Owner to provide — O-07]** | Demonstrating compliance |

## 3. SDK mechanisms (for consumers)

| Mechanism | What it does | What it does not do |
|---|---|---|
| `RetentionEvaluator` (HC-SDK-077) | Denies reads of records past their per-source maximum age; returns deletion obligations | Delete data from the consumer's storage |
| `RevocationCoordinator` (HC-SDK-079) | Denies further decisions, cancels in-flight work, opens tracked cleanup tasks, notifies listeners (for example to drop credentials) | Prove that a provider has revoked a token |
| `DeletionCoordinator` (HC-SDK-078) | Orchestrates deletion across consumer handlers; complete only with evidenced receipts; idempotent | Prove deletion in storage it cannot see; deletion is complete only when each handler returns evidence |
| `TokenStore.delete` (HC-SDK-018) | Removes the token set from the injected vault and audits the action | Revoke the token at the provider (call the provider's revocation endpoint separately) |

A consumer encodes per-source maximum ages, in whole days, in its approved `SourcePolicy`; the evaluator then
denies reads and reports deletion obligations. A deadline shorter than a day, or a deadline measured from a
user request (for example 72 hours), must be met by the consumer's own deletion jobs. The SDK cannot delete
data a consumer has copied elsewhere.

## 4. Procedure: end of a test session

1. Revoke the token at the provider where a revocation endpoint exists (for example WHOOP
   `DELETE /v2/user/access`, Google's token revocation endpoint), or remove the app in the provider's
   connected-apps settings.
2. Clear the token values from the API client's environment and vault.
3. Delete the session's request history in the API client.
4. Delete any exported files, screenshots or notes that contain provider data.
5. Record in the test results log only: date, provider, request count, pass/fail counts. No values.

## 5. Procedure: user deletion or withdrawal request

| Step | Action | Target |
|---|---|---|
| 1 | Acknowledge receipt | **[Owner to provide — O-08]** |
| 2 | Verify the requester controls the provider account (for example by asking them to confirm from the email registered with the provider, or by revoking from their provider account) | Before acting |
| 3 | Stop all access; revoke tokens at the provider | Immediately after verification |
| 4 | Delete all copies listed in section 4 | Within the provider's deadline, or the policy maximum, whichever is shorter |
| 5 | Confirm completion to the requester | On completion |
| 6 | Keep a request record without health data | Section 2 |

Data the user asks about that originates from a provider is corrected at the provider; Koras then deletes or
refreshes its copy.

## 6. Procedure: provider access ends

When a provider terminates access, the terms end, or a development application is deleted: stop all requests
immediately, delete all cached or stored provider data, and stop using the provider's brand elements
(WHOOP §7 requires this immediately).

## 7. Gaps

- No retention periods have been set by the owner (O-06, O-07, O-08).
- History deletion in the API client is manual; no automated evidence exists.
- No privacy-request channel exists yet (O-10).

See the [privacy compliance checklist](privacy-compliance-checklist.md).
