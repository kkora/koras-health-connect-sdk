# Contributing

Thanks for your interest. This repository has a single maintainer, so please read these rules before opening a
pull request. [AGENTS.md](AGENTS.md) applies equally to people and coding agents.

## Workflow

1. Branch from **`develop`** (`feat/…`, `fix/…`, `docs/…`). Never commit to `main`.
2. Make one focused change, with tests.
3. Open a pull request against `develop`. Only the owner merges, and only the owner promotes `develop` to `main`.

Pushing, merging, tagging, publishing packages, changing repository settings and registering provider
applications all require explicit owner approval.

## Commits

- Reference the feature ID: `feat(HC-SDK-052): …`, `fix(…)`, `test(…)`, `docs(…)`, `ci(…)`, `chore(…)`.
- The author identity is `kkora`. Do not add co-author trailers for AI tools or bots.

## Setup and checks

```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install --upgrade "pip>=25.1"
pip install -e . --group dev
```

Before opening a pull request, run:

```bash
ruff check src tests tooling samples && ruff format --check src tests tooling samples
mypy src
pytest --cov=koras_health_connect --cov-branch --cov-report=json:build/coverage.json
python tooling/check_coverage.py build/coverage.json
python tooling/validate_implementation.py
python tooling/scan_secrets.py
```

If you changed a contract, the public API or the reference API, regenerate the derived files and commit them:

- `python tooling/export_schemas.py`
- `python tooling/api_snapshot.py`
- `python tooling/gen_api_reference.py`
- `python tooling/postman/build_collection.py`

## Rules that keep the SDK safe

- **Synthetic data only.** Never commit real health data, real GPS routes, credentials, tokens or provider API
  responses. Fixtures come from `koras_health_connect.testing`.
- **No live provider access.** It stays disabled until an approval is recorded in the
  [provider compliance matrix](docs/implementation/provider-compliance-matrix.md). Strava (HC-SDK-002) and Oura
  (HC-SDK-007) are on policy hold: do not implement or activate access to them.
- **Core boundaries.** `koras_health_connect` must not import web frameworks, databases, MCP libraries, AI SDKs
  or HTTP clients. `tests/unit/test_architecture.py` and the conformance validator enforce this.
- **Every behaviour change has tests**, tagged `@pytest.mark.feature("HC-SDK-xxx")`. Do not weaken tests,
  coverage gates or security checks to make a build pass.
- **Planning baseline.** Do not edit `planning/validate_plan.py` or its inputs.
- **Status honesty.** Use the status vocabulary in [docs/implementation/README.md](docs/implementation/README.md).
  Locally passing tests are not provider authorization, legal compliance or production readiness.

## Reporting security issues

See [SECURITY.md](SECURITY.md). Please do not open public issues for vulnerabilities.
