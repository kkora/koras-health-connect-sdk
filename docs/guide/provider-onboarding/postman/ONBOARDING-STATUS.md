# Onboarding status tracker (five dimensions)

Last updated: 2026-12-25. This tracker separates five things that are often confused. Each column changes
independently, and **no column implies another**. A green connectivity test never means authorization,
implementation or acceptance.

| Dimension | Values | Who changes it |
|---|---|---|
| **Account registration** | NOT_STARTED · PREPARING · APPLIED · UNDER_REVIEW · REGISTERED (dev access or credentials issued) · REJECTED · ON_HOLD · NOT_APPLICABLE | Owner, from provider correspondence |
| **Connectivity** | NOT_TESTED · PASSED_n_OF_m (owner-run, manual) · FAILED · BLOCKED (gate closed) · NOT_APPLICABLE | Owner, from TEST-RESULTS-LOG.md |
| **Provider authorization** | NOT_GRANTED · PENDING · GRANTED_DEVELOPMENT · RIGHTS_VERIFIED (written rights for this architecture) · POLICY_HOLD · NOT_APPLICABLE | Owner, with a recorded evidence reference |
| **Implementation (SDK register)** | Exactly as in the generated [feature register](../../../implementation/feature-register.md) | `tooling/build_registers.py` only |
| **Formal acceptance** | NOT_ACCEPTED · ACCEPTED | Owner decision only |

The broader onboarding vocabulary (DEV_ACCESS_GRANTED, READY_FOR_IMPLEMENTATION and so on) remains in the
[provider onboarding tracker](../provider-onboarding-tracker.md).

## Status

| Feature | Provider | Account registration | Connectivity | Provider authorization | Implementation (register) | Formal acceptance |
|---|---|---|---|---|---|---|
| HC-SDK-001 | Garmin business | NOT_STARTED | NOT_TESTED | NOT_GRANTED | BLOCKED_EXTERNAL_PERMISSION | NOT_ACCEPTED |
| — | Garmin Personal (private, noncommercial) | REGISTERED (personal key) | PASSED_9_OF_9 (owner report, before 2026-12-24) | NOT_APPLICABLE (personal use only) | NOT_APPLICABLE (no SDK feature) | NOT_APPLICABLE |
| HC-SDK-002 | Strava | ON_HOLD | NOT_APPLICABLE | POLICY_HOLD | POLICY_HOLD | NOT_ACCEPTED |
| HC-SDK-003 | Apple HealthKit | PREPARING | NOT_APPLICABLE (device test passed) | NOT_GRANTED | BLOCKED_EXTERNAL_PERMISSION | NOT_ACCEPTED |
| HC-SDK-004 | Android Health Connect | PREPARING | NOT_APPLICABLE (device test passed) | NOT_GRANTED | BLOCKED_EXTERNAL_PERMISSION | NOT_ACCEPTED |
| HC-SDK-005 | Google Health API | REGISTERED (dev OAuth client: External, Testing, read-only scopes) | PASSED_6_OF_6 (owner report, before 2026-12-24) | GRANTED_DEVELOPMENT (Testing only; verification and CASA pending) | BLOCKED_EXTERNAL_PERMISSION | NOT_ACCEPTED |
| HC-SDK-006 | WHOOP | REGISTERED (dev app: Sandbox, read-only scopes) | BLOCKED | GRANTED_DEVELOPMENT (Sandbox only; distribution rights not verified) | BLOCKED_EXTERNAL_PERMISSION | NOT_ACCEPTED |
| HC-SDK-007 | Oura | ON_HOLD | NOT_APPLICABLE | POLICY_HOLD | POLICY_HOLD | NOT_ACCEPTED |
| HC-SDK-008 | Polar | REGISTERED (AccessLink client) | BLOCKED | GRANTED_DEVELOPMENT (distribution rights not verified) | BLOCKED_EXTERNAL_PERMISSION | NOT_ACCEPTED |
| HC-SDK-009 | COROS | APPLIED | NOT_APPLICABLE (no template) | NOT_GRANTED | BLOCKED_EXTERNAL_PERMISSION | NOT_ACCEPTED |
| HC-SDK-010 | Samsung Health | PREPARING | NOT_APPLICABLE (device test) | NOT_GRANTED | BLOCKED_ENVIRONMENT | NOT_ACCEPTED |
| HC-SDK-011 | Suunto | UNDER_REVIEW | BLOCKED | NOT_GRANTED | BLOCKED_EXTERNAL_PERMISSION | NOT_ACCEPTED |
| HC-SDK-012 | FIT import | NOT_APPLICABLE (licence question) | NOT_APPLICABLE | PENDING (written clarification to be requested, SDK-D11) | BLOCKED_EXTERNAL_PERMISSION | NOT_ACCEPTED |

## Notes

- **Google Health (HC-SDK-005).** A development client plus passing tests is *development* access only.
  RIGHTS_VERIFIED needs OAuth verification, CASA, a user-data policy review and the SDK contract mapping.
- **Garmin Personal.** This row exists so its results are never mistaken for HC-SDK-001 evidence.
- **Updating.**
  - Change a cell only with a dated entry in the log below: date, column, old → new value, and a non-secret
    evidence reference.
  - Never edit the Implementation column by hand.

## Log

- 2026-12-24: Tracker created from owner-reported facts: Google Health dev client (External, Testing, read-only
  scopes) with 6/6 initial tests passed, and Garmin Personal 9/9 initial tests passed. No SDK status changed.
- 2026-12-25 (evidence: owner report): changes in the account registration column unless noted. WHOOP and Polar NOT_STARTED →
  REGISTERED, and provider authorization NOT_GRANTED → GRANTED_DEVELOPMENT. COROS NOT_STARTED → APPLIED. Suunto NOT_STARTED →
  UNDER_REVIEW. Apple, Android and Samsung NOT_STARTED → PREPARING. No WHOOP or Polar request was reported, so connectivity stays BLOCKED. No SDK
  status changed.
- 2026-12-26 (evidence: owner report, [iPhone record](../../../implementation/iphone-device-test.md)): Apple HealthKit
  connectivity NOT_APPLICABLE (device test) → NOT_APPLICABLE (device test passed). The register moved from BLOCKED_ENVIRONMENT
  to BLOCKED_EXTERNAL_PERMISSION. Provider authorization stays NOT_GRANTED.
