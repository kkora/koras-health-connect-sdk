# ADR-014 — Pseudonymous scope references in audit and telemetry

Status: Accepted (local engineering).

Audit events never contain raw tenant, subject, account or connection identifiers. They carry `scope_ref`, an
HMAC-SHA256 of the scope using a consumer-supplied key (random per process if not supplied). The consumer, holding
the key, can filter its own audit stream by scope; a reader of the events alone cannot recover identifiers.
Telemetry events carry no scope reference at all, only allowlisted low-cardinality attributes.
