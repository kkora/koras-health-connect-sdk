from datetime import datetime

import pytest

from koras_health_connect.models import SleepSession, SleepStage, SleepStageType, TimeInterval, measure
from koras_health_connect.normalization.metrics import map_sleep_stage
from koras_health_connect.normalization.timezones import from_local
from tests.support.records import envelope, interval
from tests.unit.metrics.w3_helpers import codes

pytestmark = pytest.mark.feature("HC-SDK-036")


def stage(label, a, b):
    return SleepStage(stage=SleepStageType(map_sleep_stage(label)), source_label=label, interval=interval(a, b))


def test_stage_mapping_traceable_and_unknown_retained():
    assert [map_sleep_stage(x) for x in ("Core", "N3", "REM", "wake", "stage_7", None)] == [
        "light",
        "deep",
        "rem",
        "awake",
        "unknown",
        "unknown",
    ]
    s = SleepSession(
        **envelope(interval=interval(0, 7200)), stages=(stage("core", 0, 3600), stage("stage_7", 3600, 7200))
    )
    assert s.stages[1].source_label == "stage_7" and "UNKNOWN_SLEEP_STAGE" in codes(s)


def test_overlap_gap_and_total_mismatch_flagged_no_inference():
    s = SleepSession(
        **envelope(interval=interval(0, 20000)),
        stages=(stage("light", 0, 4000), stage("deep", 3000, 6000), stage("rem", 8000, 9000)),
        reported_total_sleep=measure(5, "h"),
    )
    assert {"STAGE_OVERLAP", "STAGE_GAP", "REPORTED_TOTAL_DIFFERS_FROM_STAGES"} <= codes(s)
    assert len(s.stages) == 3


def test_overnight_dst_session_and_label_mismatch():
    start = from_local(datetime(2026, 3, 7, 23, 0), "America/New_York")
    end = from_local(datetime(2026, 3, 8, 7, 0), "America/New_York")
    s = SleepSession(**envelope(interval=TimeInterval(start=start, end=end)))
    assert s.interval.duration_seconds == 7 * 3600  # the spring-forward night is one hour shorter
    bad = SleepSession(
        **envelope("x", interval=interval(0, 100)),
        stages=(SleepStage(stage=SleepStageType.DEEP, source_label="rem", interval=interval(0, 50)),),
    )
    assert "STAGE_LABEL_MAPPING_MISMATCH" in codes(bad)
