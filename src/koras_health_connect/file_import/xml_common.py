"""Hardened XML parsing shared by GPX and TCX importers (ADR-007).

Uses ``defusedxml`` with DTDs, entity declarations and external references forbidden. Element
counts are bounded after parsing (the byte limit bounds parse memory). Namespaces are handled by
local name so GPX 1.0/1.1 and TCX v2 variants parse identically.
"""

from __future__ import annotations

import io
import math
from collections.abc import Iterator
from typing import cast
from xml.etree.ElementTree import Element

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import ParseError, iterparse

from koras_health_connect.core.errors import ContractValidationError, LimitExceededError
from koras_health_connect.file_import.base import ImportContext


def parse_xml(ic: ImportContext, data: bytes) -> Element:
    """Parse with DTD/entities/external references forbidden, counting elements *while* parsing so an
    element flood fails before the whole tree is materialized."""
    count = 0
    try:
        events = iterparse(
            io.BytesIO(data), events=("start",), forbid_dtd=True, forbid_entities=True, forbid_external=True
        )
        for _event, _elem in events:
            count += 1
            if count > ic.limits.max_xml_elements:
                raise LimitExceededError(details={"limit": "max_xml_elements"})
            if count % 10_000 == 0:
                ic.deadline.check()
        root = events.root
    except DefusedXmlException as exc:
        raise ContractValidationError(
            "XML uses forbidden constructs (DTD/entities/external references).", details={"check": "xml_security"}
        ) from exc
    except ParseError as exc:
        raise ContractValidationError("Malformed XML.", details={"check": "xml_syntax"}) from exc
    if root is None:
        raise ContractValidationError("Empty XML document.", details={"check": "xml_syntax"})
    ic.deadline.check()
    return cast(Element, root)


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def children(el: Element, name: str) -> Iterator[Element]:
    for c in el:
        if local(c.tag) == name:
            yield c


def child(el: Element, name: str) -> Element | None:
    return next(children(el, name), None)


def text(el: Element | None, *path: str) -> str | None:
    cur = el
    for name in path:
        if cur is None:
            return None
        cur = child(cur, name)
    if cur is None or cur.text is None:
        return None
    value = cur.text.strip()
    return value or None


def number(el: Element | None, *path: str) -> float | None:
    raw = text(el, *path)
    if raw is None:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def descendants(el: Element, name: str) -> Iterator[Element]:
    for d in el.iter():
        if local(d.tag) == name:
            yield d
