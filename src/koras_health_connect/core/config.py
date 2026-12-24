"""Validated, immutable SDK configuration (HC-SDK-084).

Defaults are safe: offline mode, no network, no live providers, telemetry off, audit required.
Invalid configuration raises ``ConfigurationError`` (HC-CFG-001) whose details name the
offending fields only; configuration never holds secrets (secrets are injected as adapters).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import Field, ValidationError, model_validator

from koras_health_connect.abstractions.contracts import ContractModel, SourceId
from koras_health_connect.core.errors import ConfigurationError, safe_error_location
from koras_health_connect.privacy.source_policy import HELD_SOURCES


class SdkMode(StrEnum):
    SYNTHETIC = "synthetic"  # synthetic sources only; for tests, samples and demos
    OFFLINE = "offline"  # synthetic + user-supplied files; no network (default)
    PRODUCTION = "production"  # test-only sources refused; secure storage and audit enforced


class FileLimits(ContractModel):
    """Resource bounds for offline importers (TD-03)."""

    max_bytes: int = Field(default=64 * 1024 * 1024, ge=1, le=1024 * 1024 * 1024)
    max_records: int = Field(default=1_000_000, ge=1)
    max_xml_elements: int = Field(default=2_000_000, ge=1)
    max_json_depth: int = Field(default=64, ge=1, le=512)
    max_csv_columns: int = Field(default=256, ge=1, le=10_000)
    max_line_bytes: int = Field(default=1024 * 1024, ge=64)
    max_parse_seconds: float = Field(default=30.0, gt=0, le=3600)


class RetrySettings(ContractModel):
    """Bounded retry budget (TD-04, HC-SDK-056)."""

    max_attempts: int = Field(default=5, ge=1, le=20)
    base_delay_seconds: float = Field(default=0.5, ge=0, le=60)
    max_delay_seconds: float = Field(default=30.0, ge=0, le=600)
    max_retry_after_seconds: float = Field(default=300.0, ge=0, le=3600)
    jitter: bool = True


class SDKConfig(ContractModel):
    mode: SdkMode = SdkMode.OFFLINE
    allow_network: bool = False
    enabled_live_providers: frozenset[SourceId] = frozenset()
    file_limits: FileLimits = Field(default_factory=FileLimits)
    retry: RetrySettings = Field(default_factory=RetrySettings)
    telemetry_enabled: bool = False
    audit_required: bool = True
    decision_ttl_seconds: int = Field(default=300, ge=1, le=3600)
    max_page_size: int = Field(default=500, ge=1, le=10_000)

    @model_validator(mode="after")
    def _safe(self) -> SDKConfig:
        held = self.enabled_live_providers & HELD_SOURCES
        if held:
            raise ValueError("held sources cannot be enabled")
        if self.enabled_live_providers and not self.allow_network:
            raise ValueError("live providers require allow_network")
        if self.allow_network and self.mode is not SdkMode.PRODUCTION:
            raise ValueError("network access is only permitted in production mode")
        return self

    @property
    def allow_test_only_sources(self) -> bool:
        return self.mode is not SdkMode.PRODUCTION

    @property
    def production(self) -> bool:
        return self.mode is SdkMode.PRODUCTION

    @classmethod
    def load(cls, data: dict[str, Any] | None = None, **kwargs: Any) -> SDKConfig:
        """Build a config from a dict/kwargs, translating validation errors to HC-CFG-001."""
        try:
            return cls.model_validate({**(data or {}), **kwargs})
        except ValidationError as exc:
            fields = sorted({safe_error_location(e) or "<root>" for e in exc.errors()})
            raise ConfigurationError(details={"fields": ",".join(fields)[:256]}) from exc
