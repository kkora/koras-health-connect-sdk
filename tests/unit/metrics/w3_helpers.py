from koras_health_connect.models import (
    Aggregation,
    ObservationKind,
    ScoreScale,
    WellnessMetric,
    WellnessObservation,
    measure,
)
from koras_health_connect.normalization.quality import validate_record
from tests.support.records import envelope, interval


def obs(
    metric,
    value=None,
    unit=None,
    *,
    rid="o",
    kind=ObservationKind.AGGREGATE,
    method=None,
    scale=None,
    source="synthetic",
    end=3600,
    agg=Aggregation.UNKNOWN,
    **kw,
):
    v = measure(value, unit) if unit else measure(None, "count")
    return WellnessObservation(
        **envelope(rid, source=source, interval=interval(0, end)),
        metric=WellnessMetric(metric),
        kind=kind,
        aggregation=agg,
        value=v,
        method=method,
        scale=scale,
        **kw,
    )


def codes(record):
    return {i.code for i in validate_record(record).issues}


def status(record):
    return validate_record(record).status.value


SCALE_100 = ScoreScale(minimum=0, maximum=100, label="vendor-a")
SCALE_5 = ScoreScale(minimum=1, maximum=5, label="vendor-b")
