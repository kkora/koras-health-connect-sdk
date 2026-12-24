# End-to-end acceptance run (local)

This run checks the whole local flow:

- install and build the SDK;
- run every sample with synthetic data;
- validate the planning baseline and the implementation;
- run the Postman scenario;
- check the release candidate.

Each output below was captured from the run, not written by hand.

| Item | Value |
| --- | --- |
| Date | 2026-12-24 |
| Environment | Windows 11 (10.0.26200); Python 3.13.7 (primary) and 3.12.10 (clean group install); Node.js 25.8.1. Linux and macOS: hosted CI after push |
| Network | Only localhost (reference API) and package indexes (dependency installs, pip-audit). No provider endpoint was contacted. |

## Results

These figures come from the pre-push run on the FIT-free code (after the final review fixes).

| Step | Command | Result |
| --- | --- | --- |
| Lint and types | `ruff check …`, `ruff format --check …`, `mypy src` (strict) | clean (84 source files) |
| Test suite (3.13) | `pytest -q tests` | 826 passed |
| Test suite (3.12, clean venv built from dependency groups) | `pytest -q tests` | 826 passed |
| Test suite from the unpacked sdist | `pytest -q tests` | 826 passed |
| Coverage gates | `tooling/check_coverage.py` | total 94.11 % (gate 92 %); 25 security-critical modules ≥ 90 % |
| Planning baseline | `tooling/validate_baseline.py` | unmodified validator: exit 1 at the document-register check (Windows path portability, see baseline-evidence.md); neutralized copy: 18/18 passed |
| Implementation conformance | `tooling/validate_implementation.py` | PASSED; every ledger test exists and passed |
| Secret scan | tree, the full history of added lines, and the built sdist and wheel | 0 findings |
| Static analysis | `bandit -r src -ll` | no medium or high findings |
| Dependencies | `pip-audit` | no known vulnerabilities |
| Licences | `pip-licenses --fail-on <copyleft>` | passed; FIT decoding excluded pending licence ([review](fit-licensing.md)) |
| Release candidate | `tooling/release_check.py` | wheel and sdist built; clean-venv install; smoke test; SBOM with 9 components; `published: false` |
| Postman | `tooling/postman/run_newman.py` | 19 requests, 37 assertions, 0 failures |
| CI workflow | actionlint 1.7.12; action SHAs verified against release tags | clean |

## Sample output

`samples/offline/import_files.py`: JSON (synthetic workout), GPX, TCX and CSV imports, an idempotent re-import, and a malformed file rejected with a typed error. FIT is refused in this distribution.

```text
file.json: status=completed persisted=2 duplicates=0 error=None
file.json: status=completed persisted=0 duplicates=2 error=None
file.gpx: status=completed persisted=2 duplicates=0 error=None
file.tcx: status=completed persisted=2 duplicates=0 error=None
file.tcx: status=failed persisted=0 duplicates=0 error=HC-VAL-003
file.csv: status=completed persisted=2
```

`samples/synthetic_provider/sync_and_revoke.py`:

- a storage failure does not advance the checkpoint;
- the run resumes after a rate-limit retry;
- a replay is fully deduplicated;
- after revocation, sync is denied.

```text
storage failure: status=failed persisted=0 duplicates=0 retries=0 checkpoint=None error=HC-TRN-002
resume: status=completed persisted=12 duplicates=0 retries=1 checkpoint=3 error=None
replay: status=completed persisted=0 duplicates=12 retries=0 checkpoint=6 error=None
revoked: cleanup_tasks=2
after revocation: status=denied error=HC-POL-003
```

`samples/consumer_ai_disclosure/ai_disclosure_demo.py`:

```text
allowed: disclosed=4/4 withheld=['location']
payload keys: ['distance', 'elapsed_time', 'record_type', 'samples', 'sport']
wrong destination: allowed=False reasons=('context_not_ai_disclosure',)
after revocation: allowed=False disclosed=0
```

## What this run does not show

- That any provider permits integration. All 11 provider features are blocked or on hold; see the [provider compliance matrix](provider-compliance-matrix.md).
- FIT import, which is excluded pending the licence decision (SDK-D11).
- Native bridge behaviour on devices. No toolchain is available (L-03).
- Hosted CI, macOS or Linux results (L-05, L-12, L-13).
- Consumer infrastructure compliance. Encryption, deletion and audit storage are the consumer's responsibility (L-06).
- Formal acceptance, which only the owner can give.
