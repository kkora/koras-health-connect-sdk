from datetime import datetime

import pytest
from pydantic import ValidationError

from koras_health_connect.models.base import classifier_for
from koras_health_connect.models.sleep import SleepSession, SleepStage, SleepStageType
from koras_health_connect.models.values import TimeInterval
from koras_health_connect.normalization.timezones import DstResolution, from_local
from koras_health_connect.privacy.classification import field_paths
from tests.support.records import envelope, interval

pytestmark = pytest.mark.feature("HC-SDK-063")


def stage(kind, a, b, label=None):
    return SleepStage(stage=kind, source_label=label, interval=interval(a, b))


def test_stages_within_bounds_and_unknown_preserved():
    s = SleepSession(
        **envelope(interval=interval(0, 28800)),
        stages=(stage(SleepStageType.LIGHT, 0, 3600), stage(SleepStageType.UNKNOWN, 3600, 7200, "stage_x")),
    )
    assert s.stages[1].source_label == "stage_x"
    assert SleepSession.model_validate(s.to_json_dict()) == s


def test_stage_outside_session_and_open_intervals_rejected():
    with pytest.raises(ValidationError):
        SleepSession(**envelope(interval=interval(0, 3600)), stages=(stage(SleepStageType.DEEP, 0, 7200),))
    with pytest.raises(ValidationError):
        SleepSession(**envelope(interval=interval(0, None)))
    with pytest.raises(ValidationError):
        SleepStage(stage=SleepStageType.REM, interval=interval(0, None))


def test_overnight_dst_session_round_trips_source_times():
    start = from_local(datetime(2026, 11, 1, 0, 30), "America/New_York")
    end = from_local(datetime(2026, 11, 1, 1, 30), "America/New_York", dst=DstResolution.LATER)
    s = SleepSession(**envelope(interval=TimeInterval(start=start, end=end)))
    assert s.interval.duration_seconds == 7200
    assert SleepSession.model_validate(s.to_json_dict()).interval.end.original_offset_minutes == -300


def test_every_field_explicitly_classified():
    c = classifier_for(SleepSession)
    assert [p for p in field_paths(SleepSession) if c.explain("sleep", p)[1] is None] == []
