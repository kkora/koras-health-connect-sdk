"""Privacy and data-governance documents stay complete, honest and free of personal data (HC-SDK-089)."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LEGAL = ROOT / "docs" / "legal"
POLICY = LEGAL / "privacy-policy.md"
CHECKLIST = LEGAL / "privacy-compliance-checklist.md"
PROVIDERS = LEGAL / "provider-privacy-requirements.md"
PROPOSED_URL = "https://github.com/kkora/koras-health-connect-sdk/blob/main/docs/legal/privacy-policy.md"
pytestmark = pytest.mark.feature("HC-SDK-089")

DOCS = (
    "README.md",
    "privacy-policy.md",
    "data-handling-policy.md",
    "data-retention-and-deletion.md",
    "provider-privacy-requirements.md",
    "privacy-compliance-checklist.md",
)


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_all_legal_documents_exist():
    assert all((LEGAL / name).is_file() for name in DOCS)


@pytest.mark.parametrize(
    "topic",
    [
        "Koras Technologies LLC",
        "KORAS Health Connect Dev",
        "Current development status",
        "Information we collect",
        "How and why we use information",
        "Authorization and consent",
        "Credentials, tokens and storage",
        "Security",
        "How long we keep information",
        "Revoking access and withdrawing consent",
        "access, correction and deletion requests",
        "Sharing and service providers",
        "Artificial intelligence, machine learning and MCP",
        "Children",
        "regional privacy rights",
        "International transfers",
        "Contact us",
        "Effective date",
        "Version history",
    ],
)
def test_privacy_policy_covers_required_topic(topic):
    assert topic in text(POLICY)


def test_policy_is_marked_draft_until_the_owner_sets_an_effective_date():
    policy = text(POLICY)
    if "[Owner to provide — O-01" in policy:
        assert "Draft: not yet in effect" in policy


def test_every_owner_placeholder_is_tracked_in_the_checklist():
    ids = set()
    for name in DOCS:
        ids |= set(re.findall(r"\[Owner to provide — (O-\d{2})", text(LEGAL / name)))
    assert ids, "expected open owner items while the policy is a draft"
    checklist = text(CHECKLIST)
    assert all(re.search(rf"^\| {i} \|", checklist, re.M) for i in ids), sorted(ids)


def test_no_compliance_certification_is_claimed():
    claim = re.compile(
        r"(?i)\b(is|are|fully|we are)\s+(HIPAA|GDPR|CCPA|CPRA|SOC ?2|ISO ?27001)[- ](compliant|certified)"
    )
    for name in DOCS:
        assert not claim.search(text(LEGAL / name)), name


def test_no_personal_contact_data_or_secrets():
    email = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    phone = re.compile(r"\+?\d[\d\s().-]{8,}\d")
    secret = re.compile(r"(?i)(client_secret|api[_-]?key|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}")
    for name in DOCS:
        body = text(LEGAL / name)
        assert not email.search(body), name
        assert not secret.search(body), name
        assert not [m for m in phone.findall(body) if not re.fullmatch(r"[\d-]+", m.strip())], name


def test_scope_separates_sdk_dev_app_independent_apps_and_future_saas():
    policy = text(POLICY)
    for phrase in ("The SDK", "KORAS Health Connect Dev", "Independent applications", "enterprise service"):
        assert phrase in policy
    assert "does not by itself make any application compliant" in policy


def test_holds_and_ai_restrictions_are_preserved():
    policy, providers = text(POLICY), text(PROVIDERS)
    assert "Strava" in policy and "Oura" in policy and "policy hold" in policy
    assert "do not** use data obtained through KORAS Health Connect Dev to train" in policy
    for provider in (
        "Garmin",
        "Google Health API",
        "WHOOP",
        "Polar",
        "COROS",
        "Suunto",
        "Apple HealthKit",
        "Android Health Connect",
        "Samsung Health",
        "Strava",
        "Oura",
    ):
        assert re.search(rf"^## .*{re.escape(provider)}", providers, re.M), provider
    assert providers.count("POLICY_HOLD") >= 2


def test_publication_url_is_proposed_and_marked_pending():
    readme, checklist = text(LEGAL / "README.md"), text(CHECKLIST)
    assert PROPOSED_URL in readme and PROPOSED_URL in checklist
    assert "pending publication" in readme.lower() and "pending publication" in checklist.lower()
