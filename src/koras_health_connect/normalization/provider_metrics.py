"""Provider-specific metric preservation (HC-SDK-070).

Provider-specific values (vendor scores, proprietary indices) are preserved as namespaced
``ProviderMetric`` extensions with their original unit, method and scale. They are kept only
when (a) the namespace is registered, (b) the namespace belongs to the record's source, and
(c) the source policy lists the namespace. Extensions are classified RESTRICTED_UNKNOWN and are
never disclosed to AI or exported unless the policy explicitly allows it (HC-SDK-075/081).
"""

from __future__ import annotations

import threading
from collections.abc import Iterable
from enum import StrEnum
from typing import Annotated

from pydantic import StringConstraints

from koras_health_connect.abstractions.contracts import ContractModel
from koras_health_connect.core.errors import ConfigurationError
from koras_health_connect.models.base import ProviderMetric, ScoreScale
from koras_health_connect.normalization.units import resolve_unit
from koras_health_connect.privacy.source_policy import SourcePolicy


class ExtensionValueKind(StrEnum):
    NUMERIC = "numeric"
    TEXT = "text"


class ExtensionDefinition(ContractModel):
    namespace: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,31}\.[a-z][a-z0-9_.]{1,63}$")]
    value_kind: ExtensionValueKind
    unit: str | None = None
    method: Annotated[str, StringConstraints(max_length=128)] | None = None
    scale: ScoreScale | None = None
    description: Annotated[str, StringConstraints(max_length=256)] = ""

    @property
    def vendor(self) -> str:
        return self.namespace.split(".", 1)[0]


def source_vendor(source_id: str) -> str:
    """Namespace prefix owned by a source (``file.fit`` → ``fit``, ``garmin`` → ``garmin``)."""
    return source_id.split(".", 1)[1] if source_id.startswith("file.") else source_id.replace("-", "_")


class ExtensionRegistry:
    """Collision-free registry of approved extension namespaces."""

    def __init__(self, definitions: Iterable[ExtensionDefinition] = ()) -> None:
        self._defs: dict[str, ExtensionDefinition] = {}
        self._lock = threading.RLock()
        for d in definitions:
            self.register(d)

    def register(self, definition: ExtensionDefinition) -> None:
        with self._lock:
            if definition.namespace in self._defs:
                raise ConfigurationError(
                    "Extension namespace already registered.", details={"namespace": definition.namespace}
                )
            if definition.unit is not None:
                resolve_unit(definition.unit)
            self._defs[definition.namespace] = definition

    def get(self, namespace: str) -> ExtensionDefinition | None:
        with self._lock:
            return self._defs.get(namespace)

    def namespaces(self) -> list[str]:
        with self._lock:
            return sorted(self._defs)


class PreservationResult(ContractModel):
    kept: tuple[ProviderMetric, ...]
    dropped_unregistered: int = 0
    dropped_foreign_namespace: int = 0
    dropped_not_allowed: int = 0
    dropped_invalid: int = 0


def preserve_extensions(
    metrics: Iterable[ProviderMetric], *, source_id: str, policy: SourcePolicy, registry: ExtensionRegistry
) -> PreservationResult:
    """Filter candidate extensions down to those that may be retained for this source."""
    kept: list[ProviderMetric] = []
    counts = {"unregistered": 0, "foreign": 0, "not_allowed": 0, "invalid": 0}
    vendor = source_vendor(source_id)
    seen: set[str] = set()
    for m in metrics:
        definition = registry.get(m.namespace)
        if definition is None:
            counts["unregistered"] += 1
            continue
        if definition.vendor != vendor:
            counts["foreign"] += 1
            continue
        if m.namespace not in policy.extension_namespaces:
            counts["not_allowed"] += 1
            continue
        # Exactly the declared kind: an undeclared second value would bypass review.
        numeric_ok = (
            definition.value_kind is ExtensionValueKind.NUMERIC and m.value is not None and m.text_value is None
        )
        text_ok = definition.value_kind is ExtensionValueKind.TEXT and m.text_value is not None and m.value is None
        unit_ok = (
            definition.unit is None
            or m.value is None
            or m.value.original_unit is None
            or resolve_unit(m.value.original_unit) == resolve_unit(definition.unit)
        )
        if not (numeric_ok or text_ok) or not unit_ok or m.namespace in seen:
            counts["invalid"] += 1
            continue
        seen.add(m.namespace)
        # Preserve the source's declared method/scale when the metric did not carry one.
        kept.append(m.validated_copy(method=m.method or definition.method, scale=m.scale or definition.scale))
    return PreservationResult(
        kept=tuple(kept),
        dropped_unregistered=counts["unregistered"],
        dropped_foreign_namespace=counts["foreign"],
        dropped_not_allowed=counts["not_allowed"],
        dropped_invalid=counts["invalid"],
    )


#: Extensions emitted by the synthetic provider (fabricated, for tests and samples only).
SYNTHETIC_EXTENSIONS = (
    ExtensionDefinition(
        namespace="synthetic.effort_label",
        value_kind=ExtensionValueKind.TEXT,
        description="Synthetic free-text effort label",
    ),
    ExtensionDefinition(
        namespace="synthetic.device_score",
        value_kind=ExtensionValueKind.NUMERIC,
        unit="score",
        scale=ScoreScale(minimum=0, maximum=100, label="synthetic"),
        method="synthetic-v1",
        description="Synthetic vendor score; not comparable to others",
    ),
)


def default_extension_registry() -> ExtensionRegistry:
    return ExtensionRegistry(SYNTHETIC_EXTENSIONS)
