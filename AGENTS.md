# Repository instructions for humans and coding agents

These rules apply to every contributor and automated agent working in this repository.

## Identity and attribution
- The sole authorized Git contributor identity is `kkora`. Verify `git config user.name` before committing.
- Do not add AI co-author trailers (Claude, Copilot or other), bot authors or collaborators. Do not fabricate email addresses.

## Branches
- Development happens on `develop` or short-lived branches cut from it. Never commit directly to `main`.
- Do not push, merge, tag, publish packages, change GitHub settings or register provider applications without explicit owner approval.

## Data and secrets
- Synthetic data only. Never commit real health data, real GPS routes, credentials, tokens or provider API responses.
- Live provider access is disabled by default and stays disabled until a recorded approval exists (see `docs/implementation/provider-compliance-matrix.md`).
- Strava (HC-SDK-002) and Oura (HC-SDK-007) are on policy hold. Do not implement or activate access to them.

## Engineering rules
- The core package `koras_health_connect` must not import web frameworks, databases, MCP libraries, AI SDKs or hosted infrastructure. `tests/unit/test_architecture.py` enforces this.
- Every behaviour change needs tests. Tag feature tests with `@pytest.mark.feature("HC-SDK-xxx")`.
- Commit messages reference the feature ID: `feat(HC-SDK-085): ...`, `test(...)`, `fix(...)`, `docs(...)`.
- Do not weaken tests, coverage gates or security checks to make a build pass.
- `planning/validate_plan.py` is the preserved planning-baseline validator. Do not edit it. Run `python tooling/validate_baseline.py` for baseline evidence and `python tooling/validate_implementation.py` for implementation conformance.

## Status honesty
- Locally passing tests are not provider authorization, legal compliance, production readiness or formal acceptance. Use the status vocabulary in `docs/implementation/README.md`.
