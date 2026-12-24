# ADR-006 — Bounded FIT decoder without a vendor SDK

Status: Accepted (local engineering), distribution readiness BLOCKED pending SDK-D11.

The SDK decodes the FIT binary container (file header, definition/data messages, compressed-timestamp headers,
developer-field skipping, CRC-16) and a documented subset of profile messages (file_id, session, lap, record, sport)
from the publicly described protocol. No Garmin FIT SDK source, binary or sample file is copied or redistributed.
Synthetic fixtures are produced by the repository's own encoder (`tooling/fixtures/fit_writer.py`).

Open item: the owner must review the FIT protocol licence terms (SDK-D11) before the FIT importer is included in a
public release. Until then HC-SDK-012 distribution readiness is BLOCKED even though it is implemented and tested locally.
