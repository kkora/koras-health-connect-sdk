"""Export versioned JSON Schema snapshots (ADR-003, HC-SDK-085/095) into schemas/v1/.

Usage: python tooling/export_schemas.py [--check]   (--check fails if snapshots differ)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import TypeAdapter

from koras_health_connect import SCHEMA_VERSION
from koras_health_connect.abstractions.contracts import RequestContext
from koras_health_connect.mobile.handoff import NativeHandoffEnvelope
from koras_health_connect.models import (
    ActivityRecord,
    AnyRecord,
    BodyMeasurement,
    PerformanceRecord,
    SleepSession,
    WellnessObservation,
    WorkoutRecord,
)
from koras_health_connect.privacy.consent import ConsentGrant
from koras_health_connect.privacy.source_policy import SourcePolicy
from koras_health_connect.synchronization.checkpoint import Checkpoint, DurableAck

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "schemas" / "v1"
BASE = "https://github.com/kkora/koras-health-connect-sdk/schemas/v1/"

MODELS = {
    "activity-record": ActivityRecord,
    "workout-record": WorkoutRecord,
    "wellness-observation": WellnessObservation,
    "sleep-session": SleepSession,
    "body-measurement": BodyMeasurement,
    "performance-record": PerformanceRecord,
    "request-context": RequestContext,
    "consent-grant": ConsentGrant,
    "source-policy": SourcePolicy,
    "durable-ack": DurableAck,
    "checkpoint": Checkpoint,
    "native-handoff": NativeHandoffEnvelope,
}


def schemas() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for name, model in MODELS.items():
        schema = model.model_json_schema(mode="serialization")
        out[name] = schema
    out["any-record"] = TypeAdapter(AnyRecord).json_schema(mode="serialization")
    for name, schema in out.items():
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        schema["$id"] = BASE + f"{name}.schema.json"
        schema["x-koras-schema-version"] = SCHEMA_VERSION
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    drift = []
    for name, schema in schemas().items():
        path = OUT / f"{name}.schema.json"
        text = json.dumps(schema, indent=2, sort_keys=True) + "\n"
        if args.check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                drift.append(name)
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
    if drift:
        print("schema snapshot drift:", ", ".join(drift))
        return 1
    print(f"{len(MODELS) + 1} schemas {'verified' if args.check else 'written'} for schema version {SCHEMA_VERSION}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
