# ADR-002 — Minimal dependency policy

Status: Accepted (local engineering).

**Mandatory runtime dependencies**
| Package | Licence | Why |
|---|---|---|
| `pydantic>=2.7,<3` | MIT | Typed, validated, frozen contracts and JSON Schema generation (HC-SDK-085) |
| `defusedxml>=0.7.1` | PSF-2.0 | Maintained hardened XML parsing for GPX/TCX (no custom XXE defence) |
| `tzdata` (Windows only) | Apache-2.0 | IANA zone data for `zoneinfo` on platforms without a system database |

**Optional extras**: `crypto` → `cryptography` (Apache-2.0/BSD) for the reference AES-256-GCM vault. The reference API (FastAPI, Uvicorn, python-multipart) is a sample with its own requirements file and is **not** an extra of the SDK package.

**Excluded from core**: web frameworks, HTTP clients, databases/ORMs, MCP, AI SDKs, telemetry backends, cloud SDKs, vendor FIT SDKs. Enforced by `tests/unit/test_architecture.py`.

Licences are re-checked by `pip-licenses` in the release checks.
