# ADR-003 — Typed contracts and versioned JSON Schema

Status: Accepted (local engineering).

- Public contracts are frozen Pydantic v2 models with `extra="forbid"`. Unknown fields are rejected, not silently kept.
- Every canonical record carries `schema_version` (semantic, independent of the package version; starts at `1.0.0`).
- JSON Schema (Draft 2020-12) snapshots are generated into `schemas/v1/` by `tooling/export_schemas.py` and committed. Compatibility tests fail if a generated schema diverges from the snapshot without a schema version decision.
- Evolution rules (HC-SDK-091/095): adding an optional field = minor; removing/renaming a field, tightening a constraint, or changing a unit = major. Enumerations are open via an explicit `unknown` member plus the original source label.
