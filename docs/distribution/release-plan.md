# SDK-DST-001 — Apache-2.0 and independent distribution proposal

Verified repo includes Apache License, Version 2.0. Source/license owner and attribution must be confirmed; choose exact copyright owner only after owner's confirmation. Apache-2.0 grants permissive reuse/commercial redistribution and explicit patent license subject to terms. It cannot grant rights to provider data, vendor SDKs, confidential materials, trademarks or private consumer code. Official license text: https://www.apache.org/licenses/LICENSE-2.0 . Maintain LICENSE and applicable notices; audit third-party dependencies and binary/vendor library rights. No copy of restricted vendor SDK, secrets or real records.

## Proposed package identity and releases
One initial Python distribution candidate `koras-health-connect-sdk` with `koras_health_connect` import and logical modules; package registry candidate PyPI (name/ownership not checked/claimed yet). Portable schema version distinct from implementation semver. Pre-release/dev artifacts remain local/approved test registry only; no package publication by default. Later native bridge packages independently validated and version-compatible. No promises of .NET/npm/Swift/Kotlin distribution until approved.

| Stage | Required |
|---|---|
| Local build rehearsal | Approved runtime and dependency locks; package/sdist/wheel or chosen ecosystem equivalent; no credentials, provider modules beyond approved scope; deterministic metadata and clean install/test |
| Release candidate | Approved scope and exact version, test/quality evidence, notices/license inventory, SBOM, vulnerability results, source commit and artifact digest, supported versions and release notes, compatibility and migration guidance |
| Registry authorization | Owner-confirmed identity/package name, trusted publishing mechanism evaluated, least-scope permissions, MFA/security where supported, no long-lived secret in repo; owner explicitly approves publishing |
| Publication | Publish only exact reviewed artifact/version; verify registry metadata/digest and fresh consumer install; record time/owner approval/release evidence |
| Rollback | Stop rollout, pin previous accepted version, document incident; registry yanking/deprecation only by owner and ecosystem rules; no rewriting previously published license/rights |

SemVer proposal: pre-1.0 changes explicitly documented; stable release promises only after public API/schema agreement and compatibility tests. No breaking changes without version/migration review. Do not automatically release on merge. Docs/PR and later publication require separate approval; provider app registration and live tests remain distinct authorization.

Public documentation: contribution policy kkora only, vulnerability reporting, no personal/health data in issues, public supported-capability table, license terms and provider permissions disclaimer, synthetic examples, compatibility matrix. 
