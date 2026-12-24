# ADR-001 — Python-first reference SDK, Python 3.12+

Status: Accepted (local engineering). Resolves SDK-D05/D06 for the reference implementation; registry name ownership not verified.

**Context.** The planning package recommends Python-first pending consumer verification. No consumer stack evidence contradicts it; Python has strong data-transformation, validation and test tooling, and the downstream SaaS is a server-side consumer.

**Decision.** One distribution `koras-health-connect-sdk`, import `koras_health_connect`, `src/` layout, hatchling build backend, typed (`py.typed`), supported runtimes CPython 3.12 and 3.13 (both available locally and tested). Native bridges are separate artefacts (ADR-011).

**Consequences.** PyPI name availability and ownership are **not** verified or claimed. Other languages consume the JSON Schemas, not copied source.
