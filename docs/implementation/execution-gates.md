# SDK-IMP-GATES — Execution gate register (implementation view)

Gate definitions are in [SDK-EXE-002](../execution/gate-register.md). Technical evidence below never equals owner approval.
States: DRAFT, READY_FOR_REVIEW, BLOCKED, APPROVED, APPROVED_WITH_LIMITS, REJECTED. "Technical evidence" lists what this branch produced.

| Gate | Owner state | Technical evidence on this branch | Outstanding prerequisites |
|---|---|---|---|
| SDK-G0 | DRAFT (local execution authorized) | Baseline evidence, ADRs, reconciliation | Signed baseline v1.0, approved scope, threat model sign-off |
| SDK-G1 | READY_FOR_REVIEW | W1 features, contract suite, policy negative tests (see feature register) | Owner/independent acceptance |
| SDK-G2 | READY_FOR_REVIEW | GPX/TCX/CSV/JSON importers, FIT refusal, abuse tests, socket guard | SDK-D11 FIT licence decision (FIT decoding excluded from the public branch) |
| SDK-G3 | READY_FOR_REVIEW | Normalization, units/time property tests, W2+W3 metric features | Owner scope approval of W3 |
| SDK-G4 | READY_FOR_REVIEW | Ack-then-CAS checkpoints, replay, cancellation, concurrency tests | Owner acceptance |
| SDK-G5 | READY_FOR_REVIEW | Security/privacy suite, pip-audit, bandit, licence scan, secret scan | Qualified privacy review |
| SDK-G6 | READY_FOR_REVIEW | Local wheel/sdist, clean-venv install, checksums, SBOM | Owner release decision |
| SDK-G7 | BLOCKED | Generic OAuth/connection/sync framework with mock transport | Per-provider agreement, entitlement, sandbox, legal review; 002/007 held |
| SDK-G8 | BLOCKED | Swift and Kotlin bridges compiled and tested in simulator, emulator and JVM; Health Connect also in a [manual phone test](android-device-test.md); [iPhone test](iphone-device-test.md) begun; Python receiver tested against their envelopes | Physical-device tests for HealthKit and Samsung, source policy approval, platform entitlements, vendor redistribution rights |
| SDK-G9 | BLOCKED | Release procedure documented, no publication | Owner authorization, registry identity |
| SDK-G10 | BLOCKED | Adoption guide, synthetic consumer example | SDK release, private product gates |
