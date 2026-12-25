"""HC-SDK-090 / HC-SDK-089: the provider onboarding Postman package is current, read-only, secret-free and gated.

Structure and synthetic checks only: nothing here contacts a provider.
"""

import copy
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "samples" / "provider_onboarding" / "postman"
DOCS = ROOT / "docs" / "guide" / "provider-onboarding" / "postman"
sys.path.insert(0, str(ROOT / "tooling" / "provider_onboarding"))

import validate  # noqa: E402

ONBOARDING = OUT / "koras-provider-onboarding.postman_collection.json"
GOOGLE = OUT / "koras-google-health-development.postman_collection.json"
TEMPLATE = OUT / "koras-provider-onboarding.template.postman_environment.json"
GOOGLE_SCOPES = {
    "https://www.googleapis.com/auth/googlehealth.profile.readonly",
    "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly",
    "https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly",
    "https://www.googleapis.com/auth/googlehealth.sleep.readonly",
}


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def env_keys() -> set[str]:
    return {v["key"] for v in load(TEMPLATE)["values"]}


def requests(col: dict) -> list[tuple[tuple[str, ...], dict]]:
    return [(path, n) for path, n in validate.walk(col["item"]) if "request" in n]


def raw_url(req: dict) -> str:
    url = req["request"]["url"]
    return url if isinstance(url, str) else url["raw"]


@pytest.mark.feature("HC-SDK-090")
def test_public_files_are_current_and_valid():
    r = subprocess.run(
        [sys.executable, str(ROOT / "tooling" / "provider_onboarding" / "build_package.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.feature("HC-SDK-090")
def test_validator_reports_no_errors_on_committed_files():
    assert validate.check_files([ONBOARDING, GOOGLE], [TEMPLATE]) == []


@pytest.mark.feature("HC-SDK-090")
@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (lambda r: r["request"].__setitem__("method", "DELETE"), "not an allow-listed"),
        (lambda r: r["request"]["header"].append({"key": "X-Api-Key", "value": "abc123"}), "not a vault reference"),
        (lambda r: r["request"]["url"].__setitem__("raw", "{{undefined_variable_xyz}}/x"), "unresolved variable"),
        (lambda r: r["event"][0]["script"]["exec"].append("console.log(pm.response.text());"), "console."),
        (lambda r: r.__setitem__("event", []), "no assertions"),
    ],
)
def test_validator_rejects_unsafe_requests(mutate, expected):
    col = copy.deepcopy(load(GOOGLE))
    target = next(n for _, n in requests(col) if n["name"] == "Get identity")
    mutate(target)
    errors = validate.check_collection(col, env_keys())
    assert any(expected in e for e in errors), errors


@pytest.mark.feature("HC-SDK-090")
def test_validator_rejects_requests_in_held_folders_and_ungated_folders():
    col = copy.deepcopy(load(ONBOARDING))
    strava = next(i for i in col["item"] if i["name"].startswith("Strava"))
    strava["item"].append(copy.deepcopy(requests(load(GOOGLE))[0][1]))
    whoop = next(i for i in col["item"] if i["name"].startswith("WHOOP"))
    whoop["event"] = []
    errors = validate.check_collection(col, env_keys())
    assert any("held provider folder contains requests" in e for e in errors)
    assert any("gated folder lacks an activation gate" in e for e in errors)


@pytest.mark.feature("HC-SDK-090")
def test_collections_are_postman_v21_with_assertions_on_every_request():
    for path in (ONBOARDING, GOOGLE):
        col = load(path)
        assert col["info"]["schema"] == validate.SCHEMA_V21
        for _, req in requests(col):
            script = "\n".join("\n".join(e["script"]["exec"]) for e in req["event"])
            assert "pm.test(" in script and "to.have.status" in script, req["name"]


@pytest.mark.feature("HC-SDK-005")
def test_google_collection_uses_pkce_browser_callback_vault_and_exact_readonly_scopes():
    col = load(GOOGLE)
    auth = {p["key"]: p["value"] for p in col["auth"]["oauth2"]}
    assert auth["grant_type"] == "authorization_code_with_pkce"
    assert auth["clientId"] == "{{vault:google-health-client-id}}"
    assert auth["clientSecret"] == "{{vault:google-health-client-secret}}"
    assert "accessToken" not in auth and "refreshToken" not in auth
    env = {v["key"]: v["value"] for v in load(TEMPLATE)["values"]}
    assert set(env["google_health_scopes"].split()) == GOOGLE_SCOPES
    assert env["google_health_redirect_uri"] == "https://oauth.pstmn.io/v1/browser-callback"
    for key in ("whoop_redirect_uri", "polar_redirect_uri"):  # as registered by the owner
        assert env[key] == "https://oauth.pstmn.io/v1/callback"
    assert env["google_health_api_version"] == "v4"
    for _, req in requests(col):
        assert req["request"]["method"] == "GET" or validate.ALLOWED_POST.search(raw_url(req)), req["name"]


@pytest.mark.feature("HC-SDK-090")
@pytest.mark.parametrize("provider", ["garmin_business", "whoop", "polar", "suunto"])
def test_gated_provider_templates_are_skipped_until_an_approval_reference_exists(provider):
    col = load(ONBOARDING)
    gated = [n for _, n in validate.walk(col["item"]) if "gated" in n["name"] and "item" in n]
    match = [g for g in gated if f"'{provider}_activation_approval_ref'" in json.dumps(g.get("event", []))]
    assert len(match) == 1 and match[0]["item"]
    env = {v["key"]: v["value"] for v in load(TEMPLATE)["values"]}
    assert env[f"{provider}_activation_approval_ref"] == ""  # closed by default


@pytest.mark.feature("HC-SDK-002")
@pytest.mark.feature("HC-SDK-007")
def test_held_and_documentation_only_providers_have_no_requests():
    col = load(ONBOARDING)
    for prefix in ("Strava", "Oura", "COROS", "Apple HealthKit", "Android Health Connect", "Samsung", "FIT"):
        folder = next(i for i in col["item"] if i["name"].startswith(prefix))
        assert folder["item"] == [], prefix
    text = ONBOARDING.read_text(encoding="utf-8") + GOOGLE.read_text(encoding="utf-8")
    assert "strava.com/api" not in text and "api.ouraring.com" not in text


@pytest.mark.feature("HC-SDK-001")
@pytest.mark.feature("HC-SDK-012")
def test_public_package_contains_no_garmin_personal_or_fit_material():
    for p in OUT.glob("*.json"):
        text = p.read_text(encoding="utf-8")
        assert "personal.connectapi.garmin.com" not in text
        assert "personalapitoken" not in text
        assert "download-service" not in text
    assert not list(ROOT.glob("samples/**/*garmin-personal*"))
    if not (ROOT / ".git").exists():  # unpacked source distribution: nothing can be staged from it
        return
    ignored = subprocess.run(["git", "check-ignore", "-q", "private/postman/out/x.json"], cwd=ROOT, check=False)
    assert ignored.returncode == 0  # private artifacts can never be staged by accident


@pytest.mark.feature("HC-SDK-090")
def test_environment_template_holds_no_secrets_or_personal_identifiers():
    env = load(TEMPLATE)
    assert validate.check_environment(env) == []
    text = TEMPLATE.read_text(encoding="utf-8")
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}", text)  # no email address
    assert not re.search(r"apps\.googleusercontent\.com|GOCSPX-", text)  # no Google client ID or secret
    for v in env["values"]:
        if v["key"].endswith(("_activation_approval_ref", "_next_page_token", "_next_token")):
            assert v["value"] == ""


@pytest.mark.feature("HC-SDK-089")
def test_vault_setup_documents_every_vault_reference_used():
    refs = set()
    for p in (ONBOARDING, GOOGLE):
        refs |= set(re.findall(r"\{\{vault:([a-z0-9-]+)\}\}", p.read_text(encoding="utf-8")))
    vault_doc = (DOCS / "VAULT-SETUP.md").read_text(encoding="utf-8")
    assert refs and all(f"`{r}`" in vault_doc for r in refs), refs
    assert "`garmin-personal-api-key`" in vault_doc


@pytest.mark.feature("HC-SDK-089")
def test_registration_and_status_docs_cover_every_outstanding_feature():
    reg = (DOCS / "PROVIDER-REGISTRATION.md").read_text(encoding="utf-8")
    status = (DOCS / "ONBOARDING-STATUS.md").read_text(encoding="utf-8")
    for n in range(1, 13):
        fid = f"HC-SDK-{n:03d}"
        assert fid in reg and fid in status, fid
    for header in (
        "Account registration",
        "Connectivity",
        "Provider authorization",
        "Implementation",
        "Formal acceptance",
    ):
        assert header in status
    rows = [ln for ln in status.splitlines() if ln.startswith("| HC-SDK-")]
    assert len(rows) == 12 and all(ln.rstrip().endswith("| NOT_ACCEPTED |") for ln in rows)
    assert "POLICY HOLD" in reg


@pytest.mark.feature("HC-SDK-089")
def test_import_guide_lists_the_seven_steps_in_order():
    guide = (DOCS / "IMPORT-GUIDE.md").read_text(encoding="utf-8")
    steps = [
        "### 1. Import collections",
        "### 2. Import environments",
        "### 3. Select the private development environment",
        "### 4. Populate Postman Local Vault",
        "### 5. Register each provider application",
        "### 6. Run authorized requests manually",
        "### 7. Record non-sensitive test results",
    ]
    positions = [guide.index(s) for s in steps]
    assert positions == sorted(positions)
