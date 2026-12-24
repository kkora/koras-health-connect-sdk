"""Domain metric rules and helpers (HC-SDK-026..050).

These functions interpret canonical records without computing coaching, predictions or derived
scores. Each returns value-free ``QualityIssue`` lists or plain projections of source-reported data.
``domain_issues`` is invoked by ``normalization.quality.validate_record``.
"""

from __future__ import annotations

from koras_health_connect.models import ActivityRecord, CanonicalRecord, SportType
from koras_health_connect.models.base import QualityIssue, QualitySeverity


def _issue(code: str, path: str, severity: QualitySeverity = QualitySeverity.WARNING) -> QualityIssue:
    return QualityIssue(code=code, path=path, severity=severity)


# --- HC-SDK-026 Running activities --------------------------------------------------------------
RUNNING_SUB_SPORTS = frozenset({"trail", "treadmill", "track", "street", "road"})
#: Above this sustained average speed a "run" is almost certainly mislabelled (data quality only).
RUN_MAX_AVG_SPEED = 12.0  # m/s


def running_issues(a: ActivityRecord) -> list[QualityIssue]:
    if a.sport is not SportType.RUNNING:
        return []
    out = []
    if a.avg_speed.is_present and a.avg_speed.value is not None and a.avg_speed.value > RUN_MAX_AVG_SPEED:
        out.append(_issue("RUN_SPEED_IMPLAUSIBLE", "avg_speed"))
    if a.sub_sport is not None and a.sub_sport not in RUNNING_SUB_SPORTS:
        out.append(_issue("RUN_SUB_SPORT_UNMAPPED", "sub_sport"))
    if a.sub_sport == "treadmill" and a.indoor is False:
        out.append(_issue("TREADMILL_MARKED_OUTDOOR", "indoor"))
    return out


def domain_issues(record: CanonicalRecord) -> list[QualityIssue]:
    out: list[QualityIssue] = []
    if isinstance(record, ActivityRecord):
        out.extend(running_issues(record))
    return out
