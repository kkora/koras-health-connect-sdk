"""Local release-readiness check: build, clean-environment install, smoke test, SBOM and checksums.

Usage: python tooling/release_check.py   (artifacts in dist/, reports in build/release/)

It builds the sdist and wheel with ``python -m build``, creates a fresh virtual environment, installs only the
wheel (and its declared runtime dependencies) from the local file, runs a smoke test from outside the source
tree, writes a CycloneDX SBOM of that environment, and records SHA-256 checksums. Nothing is uploaded: this
script has no publishing step and must not gain one without explicit owner approval.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
OUT = ROOT / "build" / "release"

SMOKE = r"""
import json, koras_health_connect as k
from koras_health_connect import HealthConnect, ReadQuery, DataCategory
from koras_health_connect.providers.synthetic import SyntheticProviderAdapter
from koras_health_connect.testing.fixtures import synthetic_gpx
from koras_health_connect.file_import import import_file
from koras_health_connect.abstractions.contracts import RequestContext, Purpose, Destination
sdk, _ = HealthConnect.synthetic()
entry = sdk.register_adapter(SyntheticProviderAdapter(days=2))
ctx = RequestContext(tenant_id="t", subject_id="s", source_id="file.gpx",
                     purpose=Purpose.SYNC, destination=Destination.CONSUMER_STORAGE)
result = import_file(ctx, data=synthetic_gpx())
assert result.records, "GPX import produced no records"
assert "fastapi" not in __import__("sys").modules, "core must not import web frameworks"
print(json.dumps({"version": k.__version__, "public_names": len(k.__all__), "adapter": entry.state.value,
                  "imported": len(result.records)}))
"""


def run(cmd: list[str], *, check: bool = True, **kw: object) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(cmd))
    return subprocess.run(cmd, check=check, text=True, capture_output=True, **kw)  # type: ignore[call-overload]


def venv_python(venv: Path) -> Path:
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def main() -> int:
    shutil.rmtree(DIST, ignore_errors=True)
    OUT.mkdir(parents=True, exist_ok=True)
    run([sys.executable, "-m", "build", "--outdir", str(DIST), str(ROOT)])
    wheels, sdists = sorted(DIST.glob("*.whl")), sorted(DIST.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise SystemExit("expected exactly one wheel and one sdist")
    with tempfile.TemporaryDirectory() as unpacked:  # scan exactly what would ship
        import tarfile
        import zipfile

        with tarfile.open(sdists[0]) as tar:
            tar.extractall(Path(unpacked) / "sdist", filter="data")
        with zipfile.ZipFile(wheels[0]) as whl:
            whl.extractall(Path(unpacked) / "wheel")  # noqa: S202 - our own freshly built wheel
        scan = run([sys.executable, str(ROOT / "tooling" / "scan_secrets.py"), unpacked], check=False)
        if scan.returncode != 0:
            raise SystemExit("secret scan of built artifacts failed:\n" + scan.stdout)
    with tempfile.TemporaryDirectory() as tmp:
        venv = Path(tmp) / "venv"
        run([sys.executable, "-m", "venv", str(venv)])
        py = venv_python(venv)
        run([str(py), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", str(wheels[0])])
        smoke = run([str(py), "-I", "-c", SMOKE], cwd=tmp)  # -I and a temp cwd: the source tree is not importable
        summary = json.loads(smoke.stdout.strip().splitlines()[-1])
        files = run([str(py), "-m", "pip", "show", "-f", "koras-health-connect-sdk"]).stdout
        leaked = [ln.strip() for ln in files.splitlines() if ln.strip().startswith(("tests/", "samples/", "tooling/"))]
        if leaked:
            raise SystemExit(f"wheel ships non-package files: {leaked[:5]}")
        sbom = OUT / "sbom.cdx.json"
        run(
            [
                sys.executable,
                "-m",
                "cyclonedx_py",
                "environment",
                "--output-format",
                "JSON",
                "--output-file",
                str(sbom),
                str(py),
            ]
        )
        installed = run([str(py), "-m", "pip", "list", "--format", "json", "--disable-pip-version-check"]).stdout
    checksums = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (*wheels, *sdists)}
    (OUT / "SHA256SUMS").write_text("".join(f"{h}  {n}\n" for n, h in checksums.items()), encoding="utf-8")
    components = json.loads(sbom.read_text(encoding="utf-8")).get("components", [])
    report = {
        "artifacts": checksums,
        "smoke": summary,
        "clean_env_packages": sorted(f"{p['name']}=={p['version']}" for p in json.loads(installed)),
        "sbom_components": len(components),
        "published": False,
    }
    (OUT / "release-check.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
