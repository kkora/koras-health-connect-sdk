# SDK-IMP-TDR — Technical decision register

Routine engineering decisions not large enough for an ADR. Thresholds marked *baseline-derived* were set after measuring.

| ID | Decision | Rationale |
|---|---|---|
| TD-01 | Build backend hatchling; version single-sourced in `koras_health_connect/_version.py` | Simple, standards-based, no setup.py |
| TD-02 | Record IDs are UUIDv5 over (tenant, subject, source namespace, source record ID, version) | Deterministic idempotent replay; scoped so identical source IDs in different tenants never collide |
| TD-03 | Default `FileLimits`: 64 MiB, 1,000,000 records, 2,000,000 XML elements, JSON depth 64, 30 s | Generous for real exports while bounding memory; configurable |
| TD-04 | Retry defaults: 5 attempts, base 0.5 s, cap 30 s, full jitter, honour Retry-After up to 300 s | Standard exponential backoff; capped |
| TD-05 | Dedup candidate window: start within 120 s, duration within 5 %, distance within 3 % (when both present) | Conservative; produces candidates only, never merges |
| TD-06 | Telemetry attribute allowlist with enum-only values; strings over 64 chars rejected | Bounded cardinality, no identifiers |
| TD-07 | Tests are tagged `@pytest.mark.feature("HC-SDK-xxx")`; one test may serve several features | Machine-readable traceability |
| TD-08 | Coverage gate (*baseline-derived*): see `pyproject.toml` `fail_under`, and security-critical module gate in `tooling/check_coverage.py` | Set after first full run, not invented |
| TD-09 | Network guard in tests: `socket.socket.connect` patched to raise except for loopback in reference-API tests | Proves offline behaviour |
| TD-10 | Upstream credential revocation is gated by `PolicyEngine.credential_revocation_allowed` (APPROVED, live access, not held, provider enabled, network allowed). It does **not** require consent or `upstream_deletion_allowed` | Revoking a credential only reduces access, and consent is usually what was just withdrawn; deleting provider data remains gated by `upstream_deletion_allowed` |
| TD-11 | Held provider families match by prefix after stripping punctuation (`stravaapi`, `ouraring`, `stravaganza` are all held) | A false positive only denies access; a missed variant would reopen a policy hold |
