# Samples (synthetic and offline only)

| Sample | Shows |
|---|---|
| [offline/import_files.py](offline/import_files.py) | Importing synthetic JSON, GPX, TCX and CSV files, idempotent re-import, a malformed file (FIT is refused pending the licence review) |
| [synthetic_provider/sync_and_revoke.py](synthetic_provider/sync_and_revoke.py) | Manual sync with retries, storage failure and resume, revocation and denial |
| [consumer_ai_disclosure/ai_disclosure_demo.py](consumer_ai_disclosure/ai_disclosure_demo.py) | How a downstream MCP/AI consumer must ask the SDK first: allowed, partially withheld and denied disclosures |
| [reference_api/](reference_api/README.md) | Optional local HTTP reference API (FastAPI, loopback only) with OpenAPI spec and a Postman collection |

Run with the SDK installed (`pip install koras-health-connect-sdk` from the local wheel), e.g.
`python samples/offline/import_files.py`. Samples use fabricated data, contact no external service and print only
counts, statuses and codes. Dependencies: see [requirements.txt](requirements.txt).
