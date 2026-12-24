# ADR-012 — Optional reference API and Postman collection

Status: Accepted (local engineering).

`samples/reference_api/` is a FastAPI application that calls the real SDK (no hard-coded responses). It binds to
`127.0.0.1` by default, uses synthetic development keys mapped to synthetic tenants, has no production credentials and
uses the network-disabled transport, so it cannot contact providers. Its OpenAPI document is exported to
`samples/reference_api/openapi.json`. The Postman Collection v2.1 is generated from a declarative scenario list
(`tooling/postman/build_collection.py`) so every endpoint has positive, negative and boundary requests, and is run with
Newman by `tooling/postman/run_collection.py`. The reference API adds no feature IDs.
