# Postman / Newman run (local)

| Item | Value |
|---|---|
| Date | 2026-12-24 |
| Runner | `python tooling/postman/run_newman.py` (Newman 6.2.3 via npx, Node.js 25.8.1, Python 3.13, Windows 11) |
| Target | Reference API started by the runner on a free `127.0.0.1` port, synthetic mode, run-only development key |
| Collection | `samples/reference_api/postman/koras-reference-api.postman_collection.json` (one ordered scenario) |
| Result | 1 iteration; 19 requests, 0 failed; 19 test scripts, 0 failed; 37 assertions, 0 failed |
| Reports | `build/postman/newman-junit.xml` and `build/postman/newman-summary.json` (not committed; the key is masked) |

The scenario covers:

- the safety posture and rejection of a missing key;
- source policies, with Strava and Oura on hold;
- sync denied without consent, then consent, sync and a deduplicated replay;
- stored records;
- the held provider refused;
- GPX import, denied and then allowed after file consent;
- the AI disclosure decision withholding location;
- CSV export;
- deletion with a receipt;
- the pseudonymous audit trail;
- revocation with completed cleanup, after which stored records are gone and sync is denied.

[TRACEABILITY.md](../../samples/reference_api/TRACEABILITY.md) maps every request to its feature IDs.

The pass rate was measured on one local run against synthetic data. It says nothing about any live provider, hosted CI or production behaviour.
