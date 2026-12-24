# SDK-ARC-003 — Proposed repository and folder structure

Target: public personal repository `kkora/koras-health-connect-sdk`; observed main and Apache-2.0 LICENSE. This is a target tree, not created code. Only approved planning docs may be committed in planning PR; no placeholder provider implementation or CI activation before implementation authorization.

```text
koras-health-connect-sdk/
  README.md
  LICENSE
  NOTICE                     # if applicable, audited notices
  CHANGELOG.md
  SECURITY.md
  CONTRIBUTING.md
  AGENTS.md                    # sole kkora identity and gate rules
  pyproject.toml               # proposed; implementation gate
  src/
    koras_health_connect/
      abstractions/
      core/
      models/
      normalization/
      privacy/
      authentication/          # future conditional cloud integration
      connections/
      synchronization/
      observability/
      file_import/
        fit/
        gpx/
        tcx/
        tabular/
      providers/
        synthetic/
        <approved-source>/     # only after source permission
  schemas/                     # versioned canonical JSON Schemas
  mobile/
    ios/                       # future conditional bridge
    android/                   # future conditional bridge
  fixtures/
    synthetic/
  tests/
    unit/
    contract/
    integration/
    security/
    compatibility/
    release/
  samples/                      # synthetic/offline only initially
  tooling/                      # validation, schema, build utilities
  docs/
    governance/
    discovery/
    architecture/
    features/
      specs/
    security/
    testing/
    execution/
    distribution/
    adoption/
  planning/                     # traceability, validation and scope data
  .github/
    workflows/                  # planned only, not enabled
    pull_request_template.md
```

Naming is a proposal until language and distribution decision. Avoid needlessly independent packages: logical modules inside one Python distribution first, optional extras when they isolate optional dependencies. Provider-specific modules not allowed to depend on private platform; core not allowed to import provider implementations. Native bridge release separately gated. Do not add SDK implementation files in planning branch. 
