"""Build and test the native bridges (HC-SDK-003, HC-SDK-004, HC-SDK-010) and check them against the Python receiver.

Usage: python tooling/native_checks.py [ios] [ios-ui] [android] [emulator] [--update-golden]
       (no step named: ios and android)

Steps
- ios:      Swift package tests in the iOS simulator, plus an unsigned device build of the test app (needs Xcode).
- ios-ui:   two copies of the test app, under different bundle IDs, write synthetic samples to the real HealthKit; one
            selects sources and tracks changes. Runs in a fresh simulator that is deleted afterwards.
- android:  Kotlin unit tests, Android lint, test apps and instrumentation APK (needs the Android SDK and a JDK 17+).
- emulator: instrumentation tests against the real Health Connect service, with a second app that writes and deletes
            records. Needs a running emulator; if several devices
            are attached, set ANDROID_SERIAL. A physical device is refused, because the test writes synthetic records.

``ios`` and ``android`` also have the native code sign synthetic envelopes with a key generated for this run, which the
Python receiver must then accept (and must refuse once tampered with). ``--update-golden`` stores new envelopes, signed
with the public test key, as fixtures for the normal test suite.

Each step writes build/native/evidence/<step>.json, so steps can run side by side. The files hold versions and
outcomes only: no device names, serial numbers,
signing identities or health data. Set JAVA_HOME to choose the JDK for Gradle.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IOS, ANDROID = ROOT / "mobile" / "ios", ROOT / "mobile" / "android"
OUT = ROOT / "build" / "native"
INTEROP = OUT / "interop"
GOLDEN = ROOT / "tests" / "fixtures" / "native_handoff"
#: Public test vector key (32 x "h"), the same one tests/unit/mobile uses. It protects nothing.
GOLDEN_KEY = b"h" * 32
TEST_PACKAGE = "com.koras.healthconnect.bridge.test"
WRITER_PACKAGE = "com.koras.healthconnect.testwriter"
sys.path[:0] = [str(ROOT), str(ROOT / "src")]


class StepFailed(Exception):
    pass


def run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(
        cmd, cwd=cwd, env={**os.environ, **(env or {})}, capture_output=True, text=True, check=False, timeout=900
    )
    output = done.stdout + done.stderr
    if done.returncode != 0:
        interesting = [ln for ln in output.splitlines() if re.search(r"error:|FAILED|failed|^e: ", ln)]
        raise StepFailed(f"{Path(cmd[0]).name} exited with {done.returncode}\n" + "\n".join(interesting[-25:]))
    return output


# --- iOS ---
def newest_simulator() -> tuple[str, str]:
    """(device type, runtime) of a plain iPhone on the newest installed iOS."""
    data = json.loads(run(["xcrun", "simctl", "list", "-j"], ROOT))
    runtimes = [r for r in data["runtimes"] if r["isAvailable"] and r["platform"] == "iOS"]
    runtime = max(runtimes, key=lambda r: [int(x) for x in r["version"].split(".")])
    phones = [d for d in runtime["supportedDeviceTypes"] if re.fullmatch(r"iPhone \d+", d["name"])]
    phone = max(phones or runtime["supportedDeviceTypes"], key=lambda d: d["name"])
    return phone["identifier"], runtime["identifier"]


def in_simulator(cmd: list[str], cwd: Path, env: dict[str, str] | None = None, install: Path | None = None) -> str:
    """Run ``xcodebuild`` on a simulator created for this run, so no earlier data or permission can leak in."""
    device, runtime = newest_simulator()
    udid = run(["xcrun", "simctl", "create", "koras-native-check", device, runtime], ROOT).strip()
    try:
        if install:
            run(["xcrun", "simctl", "bootstatus", udid, "-b"], ROOT)
            run(["xcrun", "simctl", "install", udid, str(install)], ROOT)
        return run([*cmd, "-destination", f"id={udid}"], cwd, env)
    finally:
        subprocess.run(["xcrun", "simctl", "shutdown", udid], check=False, capture_output=True)
        subprocess.run(["xcrun", "simctl", "delete", udid], check=False, capture_output=True)


def executed(output: str) -> dict[str, int]:
    cases = re.findall(r"Test [Cc]ase '.*?' (passed|failed|skipped)", output)
    count = {k: cases.count(k) for k in ("passed", "failed", "skipped")}
    if not count["passed"] or count["failed"] or count["skipped"]:
        raise StepFailed(f"expected only passing tests, got {count}")
    return count


def ios(key: bytes) -> dict[str, object]:
    env = {"TEST_RUNNER_KORAS_HANDOFF_OUT": str(INTEROP), "TEST_RUNNER_KORAS_HANDOFF_KEY": key.hex()}
    cmd = ["xcodebuild", "test", "-scheme", "KorasHealthConnectBridge", "-derivedDataPath", str(OUT / "ios")]
    tests = executed(in_simulator(cmd, IOS, env))
    app = ["-project", "TestApp/KorasBridgeTestApp.xcodeproj", "-scheme", "KorasBridgeTestApp"]
    run(
        [
            *("xcodebuild", "build", *app, "-destination", "generic/platform=iOS"),
            *("CODE_SIGNING_ALLOWED=NO", "-derivedDataPath", str(OUT / "ios-device")),
        ],
        IOS,
    )
    return {"tests": tests, "device_build": "unsigned", "interop": verify(["ios_healthkit"], key)}


def ios_ui(_key: bytes) -> dict[str, object]:
    app = ["-project", "TestApp/KorasBridgeTestApp.xcodeproj", "-scheme", "KorasBridgeTestApp"]
    simulator = ["-destination", "generic/platform=iOS Simulator"]
    writer = OUT / "ios-writer"
    bundle_id = [f"PRODUCT_BUNDLE_IDENTIFIER={WRITER_PACKAGE}"]
    run(["xcodebuild", "build", *app, *simulator, *bundle_id, "-derivedDataPath", str(writer)], IOS)
    cmd = ["xcodebuild", "test", *app, "-derivedDataPath", str(OUT / "ios-app")]
    built = writer / "Build/Products/Debug-iphonesimulator/KorasBridgeTestApp.app"
    output = in_simulator(cmd, IOS, {"TEST_RUNNER_KORAS_WRITER": WRITER_PACKAGE}, install=built)
    return {"tests": executed(output), "data": "synthetic", "writing_apps": 2}


# --- Android ---
def gradle_binary() -> Path:
    """The Gradle version pinned in gradle-wrapper.properties, downloaded once and checked against its SHA-256."""
    text = (ANDROID / "gradle/wrapper/gradle-wrapper.properties").read_text(encoding="utf-8")
    props = dict(ln.split("=", 1) for ln in text.splitlines() if "=" in ln and not ln.startswith("#"))
    url = props["distributionUrl"].replace("\\:", ":")
    name = url.rsplit("/", 1)[1].removesuffix("-bin.zip")
    home = OUT / "gradle"
    binary = home / name / "bin" / ("gradle.bat" if os.name == "nt" else "gradle")
    if not binary.exists():
        if not url.startswith("https://services.gradle.org/"):
            raise StepFailed("unexpected Gradle download host")
        home.mkdir(parents=True, exist_ok=True)
        archive = home / f"{name}.zip"
        with urllib.request.urlopen(url, timeout=120) as response, archive.open("wb") as fh:  # noqa: S310 - host checked
            shutil.copyfileobj(response, fh)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != props["distributionSha256Sum"]:
            archive.unlink()
            raise StepFailed("the Gradle download does not match its pinned SHA-256")
        with zipfile.ZipFile(archive) as z:
            z.extractall(home / "partial")
        (home / "partial" / name).rename(home / name)  # only a complete extraction gets the final name
        archive.unlink()
        binary.chmod(0o755)
    return binary


def android_home() -> Path:
    default = Path.home() / ("Library/Android/sdk" if sys.platform == "darwin" else "Android/Sdk")
    home = Path(os.environ.get("ANDROID_HOME", default))
    if not home.exists():
        raise StepFailed("Android SDK not found; set ANDROID_HOME")
    return home


def android(key: bytes) -> dict[str, object]:
    env = {
        "ANDROID_HOME": str(android_home()),
        "KORAS_HANDOFF_OUT": str(INTEROP),
        "KORAS_HANDOFF_KEY": key.hex(),
    }
    results = ANDROID / "build" / "test-results" / "testDebugUnitTest"
    shutil.rmtree(results, ignore_errors=True)
    tasks = [":testDebugUnitTest", ":lintDebug", ":assembleDebugAndroidTest", ":testapp:lintDebug"]
    tasks += [":testwriter:lintDebug", ":testwriter:assembleDebug"]
    # The interop key changes on every run, which Gradle does not see: force the tests to run again.
    run([str(gradle_binary()), "--console=plain", *tasks, ":testapp:assembleDebug", "--rerun-tasks"], ANDROID, env)
    from defusedxml.ElementTree import parse

    suites = [parse(f).getroot() for f in results.glob("*.xml")]
    total = {k: sum(int(s.get(k, 0)) for s in suites) for k in ("tests", "failures", "errors", "skipped")}
    if not total["tests"] or total["failures"] or total["errors"] or total["skipped"]:
        raise StepFailed(f"expected only passing tests, got {total}")
    checked = verify(["android_health_connect", "samsung_health"], key)
    return {"tests": total, "lint": "clean (warnings are errors)", "interop": checked, "samsung_vendor_sdk": "not used"}


def emulator(_key: bytes) -> dict[str, object]:
    adb = str(android_home() / "platform-tools" / "adb")
    listed = [ln.split()[0] for ln in run([adb, "devices"], ROOT).splitlines()[1:] if ln.strip().endswith("device")]
    serial = os.environ.get("ANDROID_SERIAL") or (listed[0] if len(listed) == 1 else "")
    if serial not in listed or not serial.startswith("emulator-"):
        raise StepFailed("start exactly one emulator, or point ANDROID_SERIAL at one; physical devices are refused")
    built = ("build/outputs/apk/androidTest/debug", "testwriter/build/outputs/apk/debug")
    apks = [apk for folder in built for apk in (ANDROID / folder).glob("*.apk")]
    if len(apks) != 2:
        raise StepFailed("run the android step first")
    device = [adb, "-s", serial]

    def uninstall() -> None:
        for package in (TEST_PACKAGE, WRITER_PACKAGE):
            subprocess.run([*device, "uninstall", package], check=False, capture_output=True)

    uninstall()
    try:
        for apk in apks:
            run([*device, "install", "-t", str(apk)], ROOT)  # without -g: the test must start with no permission
        shell = ["shell", "am", "instrument", "-w", f"{TEST_PACKAGE}/androidx.test.runner.AndroidJUnitRunner"]
        output = run([*device, *shell], ROOT)
        api = run([*device, "shell", "getprop", "ro.build.version.sdk"], ROOT).strip()
    finally:
        uninstall()
    passed = re.search(r"^OK \((\d+) tests?\)", output, re.MULTILINE)
    if not passed:
        raise StepFailed("instrumentation failed\n" + output[:2000])
    return {"tests": {"passed": int(passed[1])}, "api_level": int(api), "data": "synthetic", "device": "emulator"}


# --- receiver ---
def verify(platforms: list[str], key: bytes) -> dict[str, str]:
    """Feed what the native code just signed to the real receiver, then to one that must refuse it."""
    from koras_health_connect.core.errors import AuthorizationError
    from tests.support.native_interop import EXPECTED_RECORDS, receive

    out: dict[str, str] = {}
    for name in platforms:
        payload = (INTEROP / f"{name}.json").read_bytes()
        signature = (INTEROP / f"{name}.sig").read_text(encoding="ascii")
        result = receive(name, payload, signature, key)
        if result.issues or len(result.records) != EXPECTED_RECORDS[name]:
            raise StepFailed(f"{name}: receiver reported {[i.code for i in result.issues]}")
        for bad_payload, bad_key in ((payload.replace(b"62", b"63", 1), key), (payload, secrets.token_bytes(32))):
            try:
                receive(name, bad_payload, signature, bad_key)
            except AuthorizationError:
                continue
            raise StepFailed(f"{name}: a tampered or wrongly signed envelope was accepted")
        out[name] = f"{len(result.records)} records accepted; tampered payload and wrong key refused"
    return out


def versions(steps: list[str]) -> dict[str, str]:
    found = {"python": platform.python_version(), "machine": platform.machine(), "system": platform.system()}
    if any(s.startswith("ios") for s in steps):
        found["xcode"] = run(["xcodebuild", "-version"], ROOT).splitlines()[0]
        found["swift"] = re.search(r"Swift version (\S+)", run(["swift", "--version"], ROOT))[1]  # type: ignore[index]
        found["simulator_runtime"] = newest_simulator()[1].rsplit(".", 1)[1]
    if "android" in steps:
        text = run([str(gradle_binary()), "--version"], ANDROID)
        for label, name in (("Gradle", "gradle"), ("Kotlin:", "gradle_kotlin"), ("Launcher JVM:", "gradle_jvm")):
            match = re.search(rf"^{label}\s+(\S+)", text, re.MULTILINE)
            found[name] = match[1] if match else "unknown"
    return found


#: Envelopes each step has its native tests write.
WRITES = {"ios": ["ios_healthkit"], "android": ["android_health_connect", "samsung_health"]}
STEPS = {"ios": ios, "ios-ui": ios_ui, "android": android, "emulator": emulator}


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    ap.add_argument("steps", nargs="*", help="ios, ios-ui, android, emulator")
    ap.add_argument("--update-golden", action="store_true")
    args = ap.parse_args()
    steps = args.steps or ["ios", "android"]
    if unknown := set(steps) - set(STEPS):
        ap.error(f"unknown step: {', '.join(sorted(unknown))}")
    INTEROP.mkdir(parents=True, exist_ok=True)
    key = GOLDEN_KEY if args.update_golden else secrets.token_bytes(32)
    evidence = OUT / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    failed = False
    for step in steps:
        (evidence / f"{step}.json").unlink(missing_ok=True)
        for file in (INTEROP / f"{n}.{ext}" for n in WRITES.get(step, []) for ext in ("json", "sig")):
            file.unlink(missing_ok=True)  # an old envelope must never stand in for a new one
        entry: dict[str, object] = {"run_at": datetime.now(UTC).isoformat(timespec="seconds")}
        try:
            entry |= {"versions": versions([step]), "outcome": "passed", **STEPS[step](key)}
        except Exception as exc:  # noqa: BLE001 - any failure must end up in the evidence, not leave none
            failed = True
            entry |= {"outcome": "failed", "reason": type(exc).__name__}
            print(f"{step}: {type(exc).__name__}: {exc}", file=sys.stderr)
        (evidence / f"{step}.json").write_text(json.dumps(entry, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({step: entry}, indent=2))
    if args.update_golden and not failed:
        GOLDEN.mkdir(parents=True, exist_ok=True)
        for file in (f"{n}.{ext}" for s in steps for n in WRITES.get(s, []) for ext in ("json", "sig")):
            shutil.copy(INTEROP / file, GOLDEN / file)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
