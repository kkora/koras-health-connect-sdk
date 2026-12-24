# SDK-IMP-BASE — Baseline evidence (pre-implementation)

| Item | Value |
|---|---|
| Repository | `kkora/koras-health-connect-sdk` (local clone) |
| Starting branch / commit | `develop` @ `d16e931` ("Rewrite README with project overview…") |
| Working tree at start | clean; branches `develop`, `main`; remotes `origin/develop`, `origin/main` |
| Implementation branch | `feat/sdk-end-to-end-implementation`, cut from `d16e931` |
| Git identity | `user.name=kkora` (pre-configured; not changed) |
| Licence | Apache License 2.0 (`LICENSE`, added in initial commit `9b912a3`) |
| Existing implementation | none (no `src/`, `pyproject.toml`, `.github/`) |
| Feature catalogue | 95 IDs HC-SDK-001…095, names identical to `planning/original-feature-ids.json` |
| Toolchain | Python 3.13.7 and 3.12, uv 0.8.22, Node 25.8.1, npm 11.11, Newman 6.2.3, Docker 29.7; Java 1.8 only; **no Swift, Kotlin or Gradle** |

## Planning validator results
`planning/validate_plan.py` was run unmodified before any change:

1. In the git working tree under Windows: fails at check 11 with a `UnicodeDecodeError`-induced mismatch, because
   `Path.read_text()` uses the cp1252 locale. With `PYTHONUTF8=1` it fails at check 16 ("Document register covers
   every delivered file exactly once") because `rglob('*')` also scans `.git/`.
2. On a clean `git archive d16e931` export with `PYTHONUTF8=1`: still fails at check 16, because the register check
   compares Windows `\` paths with POSIX paths, and `LICENSE` (pre-dating the planning package) is unregistered.
3. On a temporary copy in which only those two expressions are made portable: **18/18 checks pass, 123 registered files.**

These are validator portability defects, not planning-content defects. The original validator is preserved byte-for-byte;
`tooling/validate_baseline.py` reproduces runs 2 and 3 on demand. The planning-only assertions (no `src/`, all
features NOT_STARTED) remain true of the baseline commit and are intentionally not re-asserted against the implementation
branch; implementation conformance is checked by `tooling/validate_implementation.py`.
