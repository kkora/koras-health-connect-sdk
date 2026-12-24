# SDK-DIS-002 — Provider and file-source approval matrix

No live provider is verified/approved for this SDK on 2026-12-24. Discovery source references are in SDK-DIS-001. Further proof is mandatory; UNKNOWN is denied, not allowed. Candidate provider names do not imply partnership or endorsement.

| Feature/source | Access | Public adapter redistribution | Data processing/retention | AI disclosure | Activation status |
|---|---|---|---|---|---|
| HC-SDK-001 Garmin | UNVERIFIED | UNVERIFIED | UNVERIFIED | DENIED pending review | DISABLED |
| HC-SDK-002 Strava | POLICY HOLD | UNVERIFIED | UNVERIFIED | DENIED | HOLD |
| HC-SDK-003 Apple HealthKit | Native permission/app requirements unverified | UNVERIFIED | UNVERIFIED | DENIED pending review | DISABLED |
| HC-SDK-004 Android Health Connect | Native permission/app requirements unverified | UNVERIFIED | UNVERIFIED | DENIED pending review | DISABLED |
| HC-SDK-005 Fitbit | UNVERIFIED | UNVERIFIED | UNVERIFIED | DENIED pending review | DISABLED |
| HC-SDK-006 WHOOP | UNVERIFIED | UNVERIFIED | UNVERIFIED | DENIED pending review | DISABLED |
| HC-SDK-007 Oura | POLICY HOLD | UNVERIFIED | UNVERIFIED | DENIED | HOLD |
| HC-SDK-008 Polar | UNVERIFIED | UNVERIFIED | UNVERIFIED | DENIED pending review | DISABLED |
| HC-SDK-009 COROS | UNVERIFIED | UNVERIFIED | UNVERIFIED | DENIED pending review | DISABLED |
| HC-SDK-010 Samsung Health | Native/app rights unverified | Vendor binary rights UNVERIFIED | UNVERIFIED | DENIED pending review | DISABLED |
| HC-SDK-011 Suunto | UNVERIFIED | UNVERIFIED | UNVERIFIED | DENIED pending review | DISABLED |
| HC-SDK-012–015 file inputs | File supplied by authorized user, origin/right-to-process review required | Parser/dependency licenses UNVERIFIED | Source-specific permissions/retention | DENIED unless purpose explicitly permitted | PROPOSED, offline only |
| Synthetic provider HC-SDK-088 | Fabricated test data only | Owned fixture rights to be verified | No real personal data | Test-only consent/policy fixtures | PROPOSED |

Each approved provider record shall have identifier/version/expiry; terms URL/date and reviewer; supported access mode/platform, app/entitlement; approved data categories and precise endpoint set; consent, purpose, allowed consumers/destinations, permitted processing, retention, export, deletion obligations, source-specific AI and redistribution rules; rate/historical limits; test-access facts; public publication rights; owner signoff; revalidation schedule. Public records omit confidential account/contract identifiers and credentials.

Rights and user consent are independent prerequisites. Policy enforcement must be stricter than either when in conflict. A public SDK license is not a license to vendor data. Source unknown or unsupported => deny processing until clarified. Revocation or expired approval => disable future access, cancel pending work, document downstream deletion duties. No provider MCP is a workaround.
