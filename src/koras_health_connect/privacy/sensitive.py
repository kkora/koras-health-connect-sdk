"""GPS and sensitive data protection (HC-SDK-076).

Field filtering is classification-driven: a record is projected to a JSON-compatible dict that
contains only paths whose sensitivity is permitted and whose data category is authorized.
Precise routes, provider extensions, identity and secret fields are excluded unless explicitly
permitted. ``safe_summary`` produces log/telemetry-safe descriptions that never contain values.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from koras_health_connect.abstractions.contracts import DataCategory
from koras_health_connect.models.base import CanonicalRecord, classifier_for
from koras_health_connect.models.values import MeasuredValue, ValueStatus
from koras_health_connect.models.workout import WorkoutRecord
from koras_health_connect.privacy.classification import Sensitivity

#: Sensitivities that may appear in a projection by default.
DEFAULT_PERMITTED = frozenset({Sensitivity.ORDINARY, Sensitivity.OPERATIONAL, Sensitivity.HEALTH})

#: Fields whose presence implies a category beyond the record's own category.
_CATEGORY_FIELDS: dict[DataCategory, tuple[str, ...]] = {
    DataCategory.HEART_RATE: ("avg_heart_rate", "max_heart_rate", "heart_rate"),
    DataCategory.ENERGY: ("active_energy", "total_energy", "energy"),
}


def _walk(value: Any, path: str, keep: Callable[[str], bool]) -> Any:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            child = f"{path}.{k}" if path else k
            if isinstance(v, (dict, list)):
                sub = _walk(v, child, keep)
                if sub not in ({}, []):
                    out[k] = sub
            elif keep(child):
                out[k] = v
        return out
    if isinstance(value, list):
        walked = [_walk(item, f"{path}[]", keep) for item in value]
        # Containers emptied by filtering are dropped; scalar items are kept only if permitted.
        return [
            w
            for w, item in zip(walked, value, strict=True)
            if (isinstance(item, (dict, list)) and w not in ({}, []))
            or (not isinstance(item, (dict, list)) and keep(f"{path}[]"))
        ]
    return value


def project(
    record: CanonicalRecord,
    *,
    permitted: Iterable[Sensitivity] = DEFAULT_PERMITTED,
    allowed_categories: Iterable[DataCategory] | None = None,
    include_paths: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Return a filtered JSON dict of ``record``.

    - Paths with a sensitivity outside ``permitted`` are dropped.
    - Fields belonging to a category outside ``allowed_categories`` are dropped.
    - If ``include_paths`` is given, only paths with one of those prefixes are kept.
    """
    from fnmatch import fnmatchcase

    allowed_sens = frozenset(permitted)
    cats = frozenset(allowed_categories) if allowed_categories is not None else record.required_categories
    classifier = classifier_for(type(record))
    rtype = type(record).RECORD_TYPE
    denied_prefixes = [f for cat, fields in _CATEGORY_FIELDS.items() if cat not in cats for f in fields]
    includes = tuple(include_paths) if include_paths is not None else None

    def keep(path: str) -> bool:
        level = classifier.classify(rtype, path)
        if level not in allowed_sens:
            return False
        leaf_parts = path.replace("[]", "").split(".")
        if any(part in denied_prefixes for part in leaf_parts):
            return False
        if DataCategory.LOCATION not in cats and level is Sensitivity.LOCATION:
            return False
        if includes is None:
            return True
        return any(
            path == p or path.startswith(p + ".") or path.startswith(p + "[]") or fnmatchcase(path, p) for p in includes
        )

    data = record.to_json_dict()
    projected = _walk(data, "", keep)
    assert isinstance(projected, dict)
    return projected


def disclosure_projection(
    record: CanonicalRecord,
    *,
    allowed_categories: Iterable[DataCategory],
    allowed_extension_namespaces: Iterable[str] = (),
    provenance_fields: Iterable[str] | None = None,
    include_paths: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Projection for data leaving the consumer boundary (AI disclosure, export).

    - identity and secret fields (including record-link IDs) are never included;
    - location only if LOCATION is an allowed category;
    - extensions only individually, by approved namespace (never a blanket grant);
    - quality is reduced to its status so issue paths cannot reveal withheld fields;
    - provenance optionally reduced to an allowlist.
    """
    cats = frozenset(allowed_categories)
    permitted = {Sensitivity.ORDINARY, Sensitivity.OPERATIONAL, Sensitivity.HEALTH}
    if DataCategory.LOCATION in cats:
        permitted.add(Sensitivity.LOCATION)
    body = project(record, permitted=permitted, allowed_categories=cats, include_paths=include_paths)
    body.pop("scope", None)
    body.pop("record_id", None)
    body.pop("extensions", None)
    if "quality" in body:
        body["quality"] = {"status": record.quality.status.value}
    if provenance_fields is not None and isinstance(body.get("provenance"), dict):
        keep = set(provenance_fields)
        body["provenance"] = {k: v for k, v in body["provenance"].items() if k in keep}
    namespaces = set(allowed_extension_namespaces)
    includes = tuple(include_paths) if include_paths is not None else None
    # Only an explicit whole-extension selection counts; narrower or unknown paths fail closed.
    extensions_selected = includes is None or any(p in ("extensions", "extensions[]") for p in includes)
    if DataCategory.PROVIDER_EXTENSION in cats and namespaces and extensions_selected:
        exts = [e.to_json_dict() for e in record.extensions if e.namespace in namespaces]
        if exts:
            body["extensions"] = exts
    return body


def strip_route(record: CanonicalRecord) -> CanonicalRecord:
    """Return a copy without precise location (route points) for non-location destinations."""
    if isinstance(record, WorkoutRecord) and record.route:
        return record.validated_copy(route=())
    return record


def withhold(mv: MeasuredValue) -> MeasuredValue:
    """Replace a value removed by policy with an explicit WITHHELD marker (never zero/missing)."""
    return MeasuredValue(status=ValueStatus.WITHHELD) if mv.carries_data else mv


def safe_summary(record: CanonicalRecord) -> dict[str, Any]:
    """Value-free description for logs: type, quality status and structural counts only."""
    out: dict[str, Any] = {"record_type": type(record).RECORD_TYPE, "quality": record.quality.status.value}
    if isinstance(record, WorkoutRecord):
        out.update(laps=len(record.laps), samples=len(record.samples), route_points=len(record.route))
    out["extensions"] = len(record.extensions)
    return out
