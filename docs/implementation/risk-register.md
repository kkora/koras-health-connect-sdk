# SDK-IMP-RISK — Implementation risk register

Extends [SDK-GOV-003](../governance/risk-register.md). Baseline risks R01–R18 keep their IDs; status reflects technical mitigation only.

| ID | Risk | Implementation mitigation | Residual / status |
|---|---|---|---|
| R01 | Source access not permitted | No provider endpoints; catalog DISABLED; registration requires approved policy | Open until per-provider approval |
| R02 | Restricted data to AI | AI decision separate and deny-by-default; field filtering; tests T-HC-SDK-075/076 | Consumer must route all AI egress through the decision |
| R03 | Real data/tokens in repo | Synthetic generators only; secret scan in checks; redaction tests | Re-scan before every push |
| R04 | Cross-tenant collision | Scoped IDs, scoped stores, dedup within scope only, negative tests | Consumer storage isolation out of SDK control |
| R05 | Deletion not verifiable | Receipts with evidence; INCOMPLETE on partial; never asserts compliance | Consumer evidence required |
| R06 | File attacks | Limits, defusedxml, depth/time bounds, fuzz/property tests | Pure-Python parse time bound is cooperative, not preemptive |
| R07 | Cursor loss / skipped pages | Ack-then-CAS, replay tests, stale-cursor reset plan | — |
| R08 | Unit/zone errors | Unit registry, DST tests, property tests | — |
| R09 | Terms change | Policy versions with expiry; fail closed on expiry | Requires periodic owner re-review |
| R10 | Licence incompatibility | ADR-002 dependency set; pip-licenses report; FIT review in fit-licensing.md | FIT decoding excluded from the public branch until SDK-D11 is resolved |
| R11 | Clinical claims | No derived scores; docs and code review | — |
| R12 | Supply chain | Pinned lock for dev, pip-audit, SBOM, checksums | No signing/trusted publishing configured (D16) |
| R15 | Identity | `kkora` verified locally; no trailers | Hosted identity verification at push time |
| R17 | Mobile entitlement | Bridges compiled and tested in simulator and emulator; Health Connect also passed a manual phone test; read-only; no approval claimed | Open: the rest of the iPhone test, the Galaxy (Samsung SDK) test, HealthKit distribution entitlement, Play declaration, Samsung partnership |
| R19 (new) | Evidence drift between code and registers | Registers generated from JUnit + git; conformance validator | — |
| R20 (new) | Hosted CI unverified | Ran green on PRs #1 to #4; native builds run locally only | Re-check on every authorized push |
| R21 (new) | Held or uncleared provider data arrives through a phone's health store | Origin allowlist, empty by default, enforced on the device and in the receiver; held families refused (ADR-015) | Copied data written under another app's name cannot be detected (L-17) |
