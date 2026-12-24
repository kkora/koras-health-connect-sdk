# ADR-004 — Canonical units and time

Status: Accepted (local engineering). Resolves the energy-unit choice left open in SDK-ARC-004.

Canonical units: distance m, speed m/s, altitude m, mass kg, energy **kcal**, heart rate bpm, power W, HRV ms, SpO2 %, respiratory rate breaths/min, temperature °C, duration s, volume mL. Cadence is canonical in its sport-specific semantic (`rpm` for cycling, `spm` steps per minute for running; FIT/TCX running cadence reported per leg is converted only when the source documents that semantic).

Every measured value keeps the original value and unit when provided. Missing, invalid and unsupported are distinct states, never zero.

Time: all instants are stored as timezone-aware UTC, plus original offset, IANA zone if known, source local date and a zone-status marker (`known_zone`, `offset_only`, `utc_reported`, `unknown`). Naive local times with no zone are kept with `unknown` status and never assigned a guessed zone. DST ambiguous or non-existent local times raise unless the caller chooses an explicit resolution.
