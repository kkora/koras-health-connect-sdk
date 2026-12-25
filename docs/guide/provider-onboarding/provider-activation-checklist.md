# Provider activation checklist

Complete this checklist once per feature, in order, before its SDK status changes. A gate that is not met
keeps the feature blocked. Record evidence for every gate (a date, a reference or a link to a private record)
in the feature's tracker log. Never record a secret value.

## Gate A: rights and compliance

- [ ] **A1 Account and access.** Developer or partner access granted to the company (not a personal account);
  the onboarding status is at least DEV_ACCESS_GRANTED.
- [ ] **A2 Use and distribution rights.** Written confirmation that this architecture is permitted: a public
  open-source SDK adapter plus private SaaS use. A self-service app or a development key is not distribution
  permission.
- [ ] **A3 Data rights.** Approved data categories, purposes, destinations, retention and deletion
  obligations recorded. These become the `SourcePolicy`.
- [ ] **A4 AI/MCP position.** Explicit statement of whether downstream AI or MCP use is permitted. Default:
  AI egress stays denied (HC-SDK-075).
- [ ] **A5 Terms version.** The agreement version or effective date recorded in the
  [provider compliance matrix](../../implementation/provider-compliance-matrix.md); re-check within 90 days
  of activation.
- [ ] **A6 Holds respected.** Strava (HC-SDK-002) and Oura (HC-SDK-007) are never activated through this
  checklist. A hold is lifted only by a recorded legitimate resolution and a separately reviewed code change.
- [ ] **A7 FIT (where relevant).** FIT decoding stays excluded until SDK-D11 is resolved
  ([fit-licensing.md](../../implementation/fit-licensing.md)).
- [ ] **A8 Privacy policy.** The [privacy policy](../../legal/privacy-policy.md) is published at its public
  URL, owner-verified and in effect; it accurately describes this provider's data use; and the provider's
  privacy obligations in [provider privacy requirements](../../legal/provider-privacy-requirements.md) are
  met. A published policy alone does not activate anything.

## Gate B: technical readiness

- [ ] **B1 API version and reference.** The provider's approved API version, field reference and scopes are
  available. No mapping is invented.
- [ ] **B2 Contract mapping.** Fields are mapped to the SDK contracts with units, timezones, provenance and
  classification. Gaps are recorded rather than filled with guessed values.
- [ ] **B3 Environment.**
  - Cloud providers: an isolated authorized test account and a verified callback.
  - Native providers: a supported physical device and a successful build (`mobile/ios`, `mobile/android`),
    with toolchain versions recorded.
- [ ] **B4 Configuration only from the vault.** Secrets are loaded at runtime into `SecretStr` fields.
  Nothing secret is in code, fixtures, Postman files or docs.

## Gate C: implementation and testing

- [ ] **C1 Implementation on its own branch**, with commits that reference the feature ID and are authored
  by `kkora`.
- [ ] **C2 Contract suite** (HC-SDK-092) passes for the adapter.
- [ ] **C3 Negative tests:**
  - denial without consent or policy;
  - revocation (local and upstream);
  - deletion receipts;
  - scope escalation refused;
  - expired or rotated credentials;
  - rate limits and `Retry-After`;
  - webhook signature and replay rejection where applicable.
- [ ] **C4 Synthetic fixtures only.** Fixtures are generated or derived from public documentation, never
  from real user data or recorded provider responses.
- [ ] **C5 Live test evidence**, only when the provider permits it, with an authorized test account. The
  record is kept privately.
- [ ] **C6 Full regression is green:** tests, coverage gates, ruff, strict mypy, conformance validator,
  secret scan, bandit, pip-audit and the Postman run.

## Gate D: security and privacy review

- [ ] **D1 Independent review** of the adapter, policy and data flow. Every finding is fixed or explicitly
  accepted.
- [ ] **D2 No unauthorized disclosure.** AI and export projections are verified for the provider's
  categories. Location and extensions are withheld unless approved.
- [ ] **D3 Token handling.** Tokens are encrypted at rest, rotated with compare-and-set, and deleted on
  revocation and on member request.
- [ ] **D4 Retention** matches the strictest provider obligation (for example 72 h deletion), encoded in the
  `SourcePolicy`.

## Gate E: activation and acceptance

- [ ] **E1 Policy change.** The `SourcePolicy` is set to APPROVED with `approval_evidence_ref` and exact
  categories. This is a reviewed code or configuration change, never done by accident.
- [ ] **E2 Live enablement** happens only in the private service: `allow_network=True` plus the source in
  `enabled_live_providers`. The public SDK defaults stay offline.
- [ ] **E3 Register regenerated** with `tooling/build_registers.py` from executed tests. Statuses are never
  edited by hand.
- [ ] **E4 Hosted CI green** on the pull request.
- [ ] **E5 Owner decisions recorded separately:**
  - production authorization;
  - formal acceptance;
  - any release.

  Passing this checklist is not formal acceptance.
