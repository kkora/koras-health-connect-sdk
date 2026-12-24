# ADR-007 — Bounded, offline parsing

Status: Accepted (local engineering).

Importers accept bytes (or a path confined to a caller-provided root, resolved and checked against traversal),
sniff the format from content, and enforce `FileLimits`: maximum bytes, records, XML elements, JSON nesting depth and
wall-clock parse time. XML is parsed with `defusedxml` with DTDs, entities and external references forbidden. CSV
requires an explicit column mapping, explicit delimiter and UTF-8; formula-like cells are neutralized on export.
No importer opens network connections; tests run under a socket guard.
