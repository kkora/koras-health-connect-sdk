# Offline file import (HC-SDK-012..015)

`import_file(ctx, data=... | path=..., root=..., mapping=...)` parses a user-authorized file into canonical records. The
context source must match the detected format: `file.fit`, `file.gpx`, `file.tcx`, `file.csv` or `file.json`.

| Format | Notes |
|---|---|
| FIT | Bounded decoder of the documented binary container (CRC, endianness, compressed timestamps, developer fields skipped). No vendor SDK is bundled. **Distribution of the FIT importer awaits the owner's FIT licence review (SDK-D11).** |
| GPX | Hardened XML (no DTDs, entities or external references). Tracks → activity + workout with route. |
| TCX | Hardened XML. Laps, trackpoints and ActivityExtension speed/power/cadence. |
| CSV | Requires an explicit `ColumnMapping` (record type, delimiter, column → field + unit, time zone). |
| JSON | `{"format": "koras-hc-import", "version": "1.0", "records": [...]}` with canonical record bodies. |

Format is detected from content, not the file name. Paths must resolve inside `root`. Size, record, element, depth and
time limits apply. Records failing quality validation are rejected and reported; issues never contain values.
Precise routes are classified as location data and are excluded from default exports and AI payloads.
