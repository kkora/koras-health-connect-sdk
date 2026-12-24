"""Field-level data classification (HC-SDK-073).

Every field path is classified into a sensitivity level. Unknown or unmatched paths are
classified ``RESTRICTED_UNKNOWN``, which policy treats as the most restrictive level.

Paths are dotted (``route.latitude``); list/tuple items are addressed with ``[]``
(``laps[].distance.value``). Record-type rules classify paths generic rules do not cover
(first type match). All matching
rules are combined and the most restrictive level applies, so no rule can downgrade another.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import StrEnum
from fnmatch import fnmatchcase
from types import UnionType
from typing import Any, Union, get_args, get_origin

from pydantic import BaseModel


class Sensitivity(StrEnum):
    ORDINARY = "ordinary"
    OPERATIONAL = "operational"
    IDENTITY = "identity"
    HEALTH = "health"
    LOCATION = "location"
    SECRET = "secret"  # noqa: S105 - sensitivity label
    RESTRICTED_UNKNOWN = "restricted_unknown"


#: Higher rank = more restrictive.
SENSITIVITY_RANK: Mapping[Sensitivity, int] = {
    Sensitivity.ORDINARY: 0,
    Sensitivity.OPERATIONAL: 1,
    Sensitivity.IDENTITY: 3,
    Sensitivity.HEALTH: 4,
    Sensitivity.LOCATION: 5,
    Sensitivity.SECRET: 6,
    Sensitivity.RESTRICTED_UNKNOWN: 7,
}

#: Generic rules applying to all record types. The most restrictive matching rule applies.
GENERIC_RULES: tuple[tuple[str, Sensitivity], ...] = (
    ("*token*", Sensitivity.SECRET),
    ("*secret*", Sensitivity.SECRET),
    ("*password*", Sensitivity.SECRET),
    ("*code_verifier*", Sensitivity.SECRET),
    ("*signature*", Sensitivity.SECRET),
    ("route*", Sensitivity.LOCATION),
    ("*latitude*", Sensitivity.LOCATION),
    ("*longitude*", Sensitivity.LOCATION),
    ("*position*", Sensitivity.LOCATION),
    ("*location*", Sensitivity.LOCATION),
    ("scope.*", Sensitivity.IDENTITY),
    ("*tenant_id", Sensitivity.IDENTITY),
    ("*subject_id", Sensitivity.IDENTITY),
    ("*account_id*", Sensitivity.IDENTITY),
    ("*connection_id", Sensitivity.IDENTITY),
    ("*email*", Sensitivity.IDENTITY),
    ("extensions*", Sensitivity.RESTRICTED_UNKNOWN),
    ("provenance.consent_grant_id", Sensitivity.OPERATIONAL),
    ("provenance.*", Sensitivity.OPERATIONAL),
    ("quality*", Sensitivity.OPERATIONAL),
    ("schema_version", Sensitivity.OPERATIONAL),
    ("record_type", Sensitivity.OPERATIONAL),
    ("record_id", Sensitivity.OPERATIONAL),
    ("correlation_id", Sensitivity.OPERATIONAL),
)


class FieldClassifier:
    """Ordered rule set mapping field paths to sensitivity levels."""

    def __init__(
        self,
        generic_rules: Iterable[tuple[str, Sensitivity]] = GENERIC_RULES,
        type_rules: Mapping[str, Iterable[tuple[str, Sensitivity]]] | None = None,
    ) -> None:
        self._generic = tuple(generic_rules)
        self._typed: dict[str, tuple[tuple[str, Sensitivity], ...]] = {
            k: tuple(v) for k, v in (type_rules or {}).items()
        }

    def with_rules(self, record_type: str, rules: Iterable[tuple[str, Sensitivity]]) -> FieldClassifier:
        """Return a new classifier with additional record-type rules (consulted first)."""
        typed = dict(self._typed)
        typed[record_type] = tuple(rules) + typed.get(record_type, ())
        return FieldClassifier(self._generic, typed)

    def classify(self, record_type: str, path: str) -> Sensitivity:
        return self.explain(record_type, path)[0]

    def explain(self, record_type: str, path: str) -> tuple[Sensitivity, str | None]:
        """Return (sensitivity, matching rule pattern or None when falling back)."""
        typed = next(((lvl, pat) for pat, lvl in self._typed.get(record_type, ()) if fnmatchcase(path, pat)), None)
        # All matching generic rules are considered and the most restrictive wins, so rule order
        # cannot downgrade a path (e.g. "extensions[].location" stays RESTRICTED_UNKNOWN).
        matches = [(level, pattern) for pattern, level in self._generic if fnmatchcase(path, pattern)]
        if typed is not None:
            # A type rule refines unmatched paths but can never downgrade a generic match.
            matches.append(typed)
        if matches:
            return max(matches, key=lambda m: SENSITIVITY_RANK[m[0]])
        return Sensitivity.RESTRICTED_UNKNOWN, None

    def classify_model(self, model: type[BaseModel], record_type: str) -> dict[str, Sensitivity]:
        return {p: self.classify(record_type, p) for p in field_paths(model)}


def most_restrictive(levels: Iterable[Sensitivity]) -> Sensitivity:
    return max(levels, key=SENSITIVITY_RANK.__getitem__, default=Sensitivity.ORDINARY)


def _model_types(annotation: Any) -> list[type[BaseModel]]:
    """Return BaseModel classes nested in an annotation (through Optional/tuple/list/Union)."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    origin = get_origin(annotation)
    if origin is None:
        return []
    found: list[type[BaseModel]] = []
    for arg in get_args(annotation):
        found.extend(_model_types(arg))
    return found


def _is_sequence(annotation: Any) -> bool:
    origin = get_origin(annotation)
    if origin in (tuple, list, frozenset, set):
        return True
    if origin in (Union, UnionType):
        return any(_is_sequence(a) for a in get_args(annotation))
    return False


def field_paths(model: type[BaseModel], prefix: str = "", _seen: frozenset[type] = frozenset()) -> list[str]:
    """Enumerate leaf field paths of a model, descending into nested models."""
    paths: list[str] = []
    for name, info in model.model_fields.items():
        path = f"{prefix}{name}"
        nested = _model_types(info.annotation)
        if nested and model not in _seen:
            suffix = "[]" if _is_sequence(info.annotation) else ""
            for sub in nested:
                if sub in _seen:
                    continue
                paths.extend(field_paths(sub, f"{path}{suffix}.", _seen | {model}))
        else:
            paths.append(path)
    return sorted(set(paths))


DEFAULT_CLASSIFIER = FieldClassifier()
