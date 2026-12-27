"""Provider catalog (HC-SDK-001..011, ADR-010).

Every named provider is listed with its feature ID, access model, SDK status and the exact external
prerequisites still missing. The catalog grants nothing: activation additionally requires an
APPROVED source policy with evidence, network-enabled production configuration and the provider in
``enabled_live_providers``. Policy-hold providers can never be activated through configuration.
"""

from __future__ import annotations

from enum import StrEnum

from koras_health_connect.abstractions.contracts import ContractModel


class AccessModel(StrEnum):
    CLOUD_OAUTH = "cloud_oauth"
    PARTNER_API = "partner_api"
    NATIVE_ON_DEVICE = "native_on_device"


class CatalogStatus(StrEnum):
    BLOCKED_EXTERNAL_PERMISSION = "blocked_external_permission"
    BLOCKED_ENVIRONMENT = "blocked_environment"
    POLICY_HOLD = "policy_hold"


class ProviderEntry(ContractModel):
    feature_id: str
    source_id: str
    display_name: str
    access_model: AccessModel
    status: CatalogStatus
    prerequisites: tuple[str, ...]
    documentation: tuple[str, ...]


CATALOG: tuple[ProviderEntry, ...] = (
    ProviderEntry(
        feature_id="HC-SDK-001",
        source_id="garmin",
        display_name="Garmin",
        access_model=AccessModel.PARTNER_API,
        status=CatalogStatus.BLOCKED_EXTERNAL_PERMISSION,
        prerequisites=(
            "Partner programme approval and evaluation environment",
            "Written authorization to combine/integrate the API (agreement s5.2)",
            "Field reference access",
            "Owner legal review (SDK-D10)",
        ),
        documentation=("https://developer.garmin.com/gc-developer-program/overview/",),
    ),
    ProviderEntry(
        feature_id="HC-SDK-002",
        source_id="strava",
        display_name="Strava",
        access_model=AccessModel.CLOUD_OAUTH,
        status=CatalogStatus.POLICY_HOLD,
        prerequisites=(
            "Policy hold SDK-D09: legal and owner reconsideration",
            "API Policy s5.3 bars AI use; s5.4 bars combining data",
        ),
        documentation=("https://www.strava.com/legal/api",),
    ),
    ProviderEntry(
        feature_id="HC-SDK-003",
        source_id="apple_healthkit",
        display_name="Apple HealthKit",
        access_model=AccessModel.NATIVE_ON_DEVICE,
        status=CatalogStatus.BLOCKED_EXTERNAL_PERMISSION,  # the owner's manual iPhone test passed on 2026-12-26
        prerequisites=(
            "Approved source policy with evidence (SDK-D10, SDK-D19)",
            "HealthKit entitlement and App Review",
            "Consent before third-party AI disclosure (App Review 5.1.2(i))",
        ),
        documentation=("https://developer.apple.com/documentation/HealthKit/authorizing-access-to-health-data",),
    ),
    ProviderEntry(
        feature_id="HC-SDK-004",
        source_id="android_health_connect",
        display_name="Android Health Connect",
        access_model=AccessModel.NATIVE_ON_DEVICE,
        status=CatalogStatus.BLOCKED_EXTERNAL_PERMISSION,  # the owner's manual phone test passed on 2026-12-26
        prerequisites=(
            "Approved source policy with evidence (SDK-D10, SDK-D19)",
            "Play health-apps declaration for any distributed app",
            "History and background read permissions, only if needed",
        ),
        documentation=("https://developer.android.com/health-and-fitness/health-connect/architecture",),
    ),
    ProviderEntry(
        feature_id="HC-SDK-005",
        source_id="fitbit",
        display_name="Fitbit (Google Health API)",
        access_model=AccessModel.CLOUD_OAUTH,
        status=CatalogStatus.BLOCKED_EXTERNAL_PERMISSION,
        prerequisites=(
            "Legacy Fitbit Web API shut down 2026-11-02; target Google Health API",
            "Restricted-scope OAuth verification and annual CASA",
            "Owner legal review",
        ),
        documentation=("https://developers.google.com/health/about",),
    ),
    ProviderEntry(
        feature_id="HC-SDK-006",
        source_id="whoop",
        display_name="WHOOP",
        access_model=AccessModel.CLOUD_OAUTH,
        status=CatalogStatus.BLOCKED_EXTERNAL_PERMISSION,
        prerequisites=(
            "Written rights for a public adapter (terms eff. 2026-10-06; AI/ML and cache limits)",
            "App approval beyond the development Sandbox",
        ),
        documentation=("https://developer.whoop.com/api-terms-of-use/",),
    ),
    ProviderEntry(
        feature_id="HC-SDK-007",
        source_id="oura",
        display_name="Oura",
        access_model=AccessModel.CLOUD_OAUTH,
        status=CatalogStatus.POLICY_HOLD,
        prerequisites=(
            "Policy hold SDK-D09: legal and owner reconsideration",
            "API Agreement restricts AI training and aggregator relay to AI",
        ),
        documentation=("https://cloud.ouraring.com/legal/api-agreement",),
    ),
    ProviderEntry(
        feature_id="HC-SDK-008",
        source_id="polar",
        display_name="Polar",
        access_model=AccessModel.CLOUD_OAUTH,
        status=CatalogStatus.BLOCKED_EXTERNAL_PERMISSION,
        prerequisites=("Owner review of the Polar API Limited License", "Written rights for source distribution"),
        documentation=("https://www.polar.com/accesslink-api/",),
    ),
    ProviderEntry(
        feature_id="HC-SDK-009",
        source_id="coros",
        display_name="COROS",
        access_model=AccessModel.PARTNER_API,
        status=CatalogStatus.BLOCKED_EXTERNAL_PERMISSION,
        prerequisites=("Partner API approval", "Non-public API terms and field reference"),
        documentation=("https://support.coros.com/hc/en-us/articles/17085887816340-Submit-an-API-Application",),
    ),
    ProviderEntry(
        feature_id="HC-SDK-010",
        source_id="samsung_health",
        display_name="Samsung Health",
        access_model=AccessModel.NATIVE_ON_DEVICE,
        status=CatalogStatus.BLOCKED_ENVIRONMENT,
        prerequisites=(
            "Test on a Samsung device with the vendor SDK (interface tested with a fake only)",
            "Samsung partnership approval",
            "SDK licence/redistribution review (vendor binary not bundled)",
        ),
        documentation=("https://developer.samsung.com/health/data/overview.html",),
    ),
    ProviderEntry(
        feature_id="HC-SDK-011",
        source_id="suunto",
        display_name="Suunto",
        access_model=AccessModel.PARTNER_API,
        status=CatalogStatus.BLOCKED_EXTERNAL_PERMISSION,
        prerequisites=("Partner application and agreement", "Portal access to API reference"),
        documentation=("https://apizone.suunto.com/",),
    ),
)

BY_SOURCE: dict[str, ProviderEntry] = {e.source_id: e for e in CATALOG}
BY_FEATURE: dict[str, ProviderEntry] = {e.feature_id: e for e in CATALOG}


def activation_requirements(source_id: str) -> tuple[str, ...]:
    """Everything still required before this provider could be enabled (empty only for unknown sources)."""
    entry = BY_SOURCE.get(source_id)
    if entry is None:
        return ()
    generic = (
        "APPROVED SourcePolicy with approval_evidence_ref",
        "SDKConfig(mode=production, allow_network=True)",
        "source listed in enabled_live_providers",
        "provider-specific CloudProviderSpec reviewed against official documentation",
        "sandbox contract tests",
    )
    if entry.status is CatalogStatus.POLICY_HOLD:
        return (*entry.prerequisites, "cannot be activated by configuration while on hold")
    if entry.access_model is AccessModel.NATIVE_ON_DEVICE:
        return (*entry.prerequisites, "physical-device test record (see mobile/README.md)")
    return (*entry.prerequisites, *generic)
