"""Synthetic provider simulator (HC-SDK-088).

Deterministic, fabricated data only. No network, no real person's data. The same seed produces
the same records (provenance ingestion time comes from the injected clock). A ``FaultPlan`` can
provoke transient failures, rate limits, malformed records, re-authorization and permanent
failures for exercising retry, pagination, denial and quality paths.
"""

from __future__ import annotations

import base64
import hashlib
import json
import random
import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

from pydantic import Field

from koras_health_connect._version import __version__
from koras_health_connect.abstractions.adapter import (
    AdapterDescriptor,
    AuthorizedReadRequest,
    Capability,
    OpaqueCursor,
    PageDiagnostic,
    ProviderAdapter,
    SourceKind,
    SyncPage,
)
from koras_health_connect.abstractions.contracts import ContractModel, DataCategory, RecordScope
from koras_health_connect.core.cancellation import CancellationToken
from koras_health_connect.core.clock import Clock, FixedClock
from koras_health_connect.core.errors import (
    ContractValidationError,
    RateLimitedError,
    ReauthorizationRequiredError,
    SourceUnavailableError,
    TransientError,
)
from koras_health_connect.models import (
    ActivityRecord,
    Aggregation,
    BodyMeasurement,
    BodyMetric,
    CadenceSemantic,
    CanonicalRecord,
    Lap,
    LapTrigger,
    ObservationKind,
    Provenance,
    ProviderMetric,
    Sample,
    SleepSession,
    SleepStage,
    SleepStageType,
    SportType,
    TimeInterval,
    TrackPoint,
    WellnessMetric,
    WellnessObservation,
    WorkoutRecord,
    measure,
)
from koras_health_connect.models.values import Instant, ZoneStatus
from koras_health_connect.privacy.isolation import scoped_record_id

SOURCE_ID = "synthetic"
BASE_TIME = datetime(2026, 1, 5, 6, 0, tzinfo=UTC)
SUPPORTED = (
    DataCategory.ACTIVITY,
    DataCategory.WORKOUT,
    DataCategory.HEART_RATE,
    DataCategory.ENERGY,
    DataCategory.LOCATION,
    DataCategory.WELLNESS,
    DataCategory.SLEEP,
    DataCategory.BODY,
    DataCategory.PROVIDER_EXTENSION,
)


class FaultPlan(ContractModel):
    """Injected faults keyed by zero-based page index."""

    transient_on_pages: frozenset[int] = frozenset()
    rate_limited_on_pages: frozenset[int] = frozenset()
    retry_after_seconds: float = 2.0
    unavailable_on_pages: frozenset[int] = frozenset()
    malformed_on_pages: frozenset[int] = frozenset()
    reauth_on_page: int | None = None
    permanent_failure_on_page: int | None = None
    #: How many attempts of a faulty page fail before it succeeds (transient kinds only).
    failures_per_page: int = Field(default=1, ge=1)


def _instant(dt: datetime) -> Instant:
    return Instant(
        utc=dt,
        zone_status=ZoneStatus.OFFSET_ONLY,
        original_offset_minutes=60,
        local_date=(dt + timedelta(hours=1)).date(),
    )


class SyntheticProviderAdapter(ProviderAdapter):
    def __init__(
        self,
        *,
        seed: int = 42,
        days: int = 14,
        faults: FaultPlan | None = None,
        clock: Clock | None = None,
        adapter_id: str = "synthetic.simulator",
        include_routes: bool = True,
    ) -> None:
        self._seed = seed
        self._days = days
        self._faults = faults or FaultPlan()
        self._clock = clock or FixedClock(BASE_TIME + timedelta(days=60))
        self._attempts: dict[int, int] = {}
        self._lock = threading.Lock()
        self._include_routes = include_routes
        self._descriptor = AdapterDescriptor(
            adapter_id=adapter_id,
            source_id=SOURCE_ID,
            source_kind=SourceKind.SYNTHETIC,
            adapter_version=__version__,
            # The simulator serves its whole fixed-date dataset: no "days back from now" history limit.
            capabilities=tuple(Capability(category=c, history_days=None) for c in SUPPORTED),
        )
        self.calls = 0

    @property
    def descriptor(self) -> AdapterDescriptor:
        return self._descriptor

    # -- cursor ---------------------------------------------------------------------------------
    def _fingerprint(self, request: AuthorizedReadRequest) -> str:
        q = request.query
        raw = json.dumps([self._seed, sorted(c.value for c in q.categories), str(q.start), str(q.end)])
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def _encode(self, offset: int, page: int, fp: str) -> OpaqueCursor:
        blob = json.dumps({"o": offset, "p": page, "f": fp}, separators=(",", ":")).encode()
        return OpaqueCursor(value=base64.urlsafe_b64encode(blob).decode())

    def _decode(self, cursor: OpaqueCursor | None, fp: str) -> tuple[int, int]:
        if cursor is None:
            return 0, 0
        try:
            data = json.loads(base64.urlsafe_b64decode(cursor.value.encode()))
            offset, page, cfp = int(data["o"]), int(data["p"]), str(data["f"])
        except (ValueError, KeyError, TypeError) as exc:
            raise ContractValidationError("Invalid continuation cursor.") from exc
        if cfp != fp or offset < 0 or page < 0:
            raise ContractValidationError("Cursor does not match this query.")
        return offset, page

    # -- data -------------------------------------------------------------------------------------
    def _provenance(self, rid: str) -> Provenance:
        return Provenance(
            source_id=SOURCE_ID,
            source_namespace="synthetic",
            source_record_id=rid,
            source_record_version="1",
            adapter_id=self._descriptor.adapter_id,
            adapter_version=__version__,
            sdk_version=__version__,
            ingested_at=self._clock.now(),
        )

    def generate(self, scope: RecordScope, categories: frozenset[DataCategory]) -> list[CanonicalRecord]:
        """All records for a scope (deterministic). Useful for tests; reads page through it."""
        rng = random.Random(self._seed)  # noqa: S311 - synthetic data, not security
        out: list[CanonicalRecord] = []
        for day in range(self._days):
            start = BASE_TIME + timedelta(days=day)
            sport = [SportType.RUNNING, SportType.CYCLING, SportType.WALKING][day % 3]
            duration = 1800 + rng.randint(0, 3600)
            distance_km = round(
                duration / 3600 * {SportType.RUNNING: 10, SportType.CYCLING: 25, SportType.WALKING: 5}[sport], 3
            )
            hr = rng.randint(115, 165)
            end = start + timedelta(seconds=duration)
            interval = TimeInterval(start=_instant(start), end=_instant(end))
            rid = f"act-{self._seed}-{day}"
            act_id = scoped_record_id(scope, "synthetic", rid, "1")
            wid = scoped_record_id(scope, "synthetic", f"wo-{self._seed}-{day}", "1")
            if DataCategory.ACTIVITY in categories:
                hr_fields = {}
                if DataCategory.HEART_RATE in categories:
                    hr_fields = {"avg_heart_rate": measure(hr, "bpm"), "max_heart_rate": measure(hr + 15, "bpm")}
                energy = (
                    {"active_energy": measure(round(duration / 60 * 9.5), "kcal")}
                    if DataCategory.ENERGY in categories
                    else {}
                )
                ext: tuple[ProviderMetric, ...] = ()
                if DataCategory.PROVIDER_EXTENSION in categories:
                    ext = (
                        ProviderMetric(namespace="synthetic.device_score", value=measure(rng.randint(40, 95), "score")),
                    )
                out.append(
                    ActivityRecord(
                        record_id=act_id,
                        scope=scope,
                        provenance=self._provenance(rid),
                        interval=interval,
                        sport=sport,
                        source_sport=sport.value,
                        elapsed_time=measure(duration, "s"),
                        moving_time=measure(duration - 60, "s"),
                        distance=measure(distance_km, "km"),
                        workout_id=wid if DataCategory.WORKOUT in categories else None,
                        cadence_semantic=CadenceSemantic.RPM if sport is SportType.CYCLING else CadenceSemantic.SPM,
                        extensions=ext,
                        **hr_fields,
                        **energy,
                    )
                )
            if DataCategory.WORKOUT in categories:
                laps = tuple(
                    Lap(
                        index=i,
                        trigger=LapTrigger.DISTANCE,
                        interval=TimeInterval(
                            start=_instant(start + timedelta(seconds=i * duration / 2)),
                            end=_instant(start + timedelta(seconds=(i + 1) * duration / 2)),
                        ),
                        distance=measure(distance_km / 2, "km"),
                    )
                    for i in range(2)
                )
                samples = tuple(
                    Sample(
                        time=_instant(start + timedelta(seconds=60 * k)),
                        heart_rate=float(hr + rng.randint(-5, 5)) if DataCategory.HEART_RATE in categories else None,
                        speed=round(distance_km * 1000 / duration, 3),
                        altitude=200.0 + k,
                    )
                    for k in range(0, duration // 60, 10)
                )
                route: tuple[TrackPoint, ...] = ()
                if DataCategory.LOCATION in categories and self._include_routes:
                    # Fabricated coordinates on a small loop around an arbitrary point in the sea.
                    route = tuple(
                        TrackPoint(
                            time=_instant(start + timedelta(seconds=60 * k)),
                            latitude=10.0 + 0.001 * k,
                            longitude=-30.0 + 0.001 * k,
                        )
                        for k in range(0, duration // 60, 10)
                    )
                out.append(
                    WorkoutRecord(
                        record_id=wid,
                        scope=scope,
                        provenance=self._provenance(f"wo-{self._seed}-{day}"),
                        interval=interval,
                        activity_id=act_id,
                        laps=laps,
                        samples=samples,
                        route=route,
                        cadence_semantic=CadenceSemantic.SPM,
                    )
                )
            if DataCategory.WELLNESS in categories:
                day_iv = TimeInterval(
                    start=_instant(start.replace(hour=0)), end=_instant(start.replace(hour=0) + timedelta(days=1))
                )
                steps_id = f"steps-{self._seed}-{day}"
                out.append(
                    WellnessObservation(
                        record_id=scoped_record_id(scope, "synthetic", steps_id, "1"),
                        scope=scope,
                        provenance=self._provenance(steps_id),
                        interval=day_iv,
                        metric=WellnessMetric.STEPS,
                        kind=ObservationKind.AGGREGATE,
                        aggregation=Aggregation.SUM,
                        value=measure(rng.randint(3000, 15000), "count"),
                    )
                )
            if DataCategory.HEART_RATE in categories and DataCategory.WELLNESS in categories:
                rhr_id = f"rhr-{self._seed}-{day}"
                out.append(
                    WellnessObservation(
                        record_id=scoped_record_id(scope, "synthetic", rhr_id, "1"),
                        scope=scope,
                        provenance=self._provenance(rhr_id),
                        interval=TimeInterval(
                            start=_instant(start.replace(hour=0)),
                            end=_instant(start.replace(hour=0) + timedelta(days=1)),
                        ),
                        metric=WellnessMetric.RESTING_HEART_RATE,
                        kind=ObservationKind.AGGREGATE,
                        aggregation=Aggregation.MINIMUM,
                        value=measure(rng.randint(48, 62), "bpm"),
                        method="synthetic-overnight",
                    )
                )
            if DataCategory.SLEEP in categories:
                s_start = start - timedelta(hours=8)
                stages = (
                    SleepStage(
                        stage=SleepStageType.LIGHT,
                        source_label="light",
                        interval=TimeInterval(start=_instant(s_start), end=_instant(s_start + timedelta(hours=3))),
                    ),
                    SleepStage(
                        stage=SleepStageType.DEEP,
                        source_label="deep",
                        interval=TimeInterval(
                            start=_instant(s_start + timedelta(hours=3)), end=_instant(s_start + timedelta(hours=5))
                        ),
                    ),
                    SleepStage(
                        stage=SleepStageType.REM,
                        source_label="rem",
                        interval=TimeInterval(
                            start=_instant(s_start + timedelta(hours=5)), end=_instant(s_start + timedelta(hours=7))
                        ),
                    ),
                )
                sid = f"sleep-{self._seed}-{day}"
                out.append(
                    SleepSession(
                        record_id=scoped_record_id(scope, "synthetic", sid, "1"),
                        scope=scope,
                        provenance=self._provenance(sid),
                        interval=TimeInterval(start=_instant(s_start), end=_instant(s_start + timedelta(hours=7))),
                        stages=stages,
                        reported_total_sleep=measure(7, "h"),
                    )
                )
            if DataCategory.BODY in categories and day % 7 == 0:
                bid = f"weight-{self._seed}-{day}"
                out.append(
                    BodyMeasurement(
                        record_id=scoped_record_id(scope, "synthetic", bid, "1"),
                        scope=scope,
                        provenance=self._provenance(bid),
                        interval=TimeInterval(start=_instant(start)),
                        metric=BodyMetric.WEIGHT,
                        value=measure(round(70 + rng.random() * 2, 2), "kg"),
                        method="scale",
                    )
                )
        return out

    def iter_records(self, scope: RecordScope, categories: frozenset[DataCategory]) -> Iterator[CanonicalRecord]:
        yield from self.generate(scope, categories)

    # -- adapter contract -----------------------------------------------------------------------
    def _maybe_fault(self, page: int) -> None:
        f = self._faults
        if f.permanent_failure_on_page == page:
            raise SourceUnavailableError("Synthetic permanent failure.", code="HC-UNAV-002")
        if f.reauth_on_page is not None and page >= f.reauth_on_page:
            raise ReauthorizationRequiredError()
        kinds = [
            (f.transient_on_pages, TransientError()),
            (f.rate_limited_on_pages, RateLimitedError(retry_after=f.retry_after_seconds)),
            (f.unavailable_on_pages, SourceUnavailableError()),
        ]
        for pages, err in kinds:
            if page in pages:
                with self._lock:
                    n = self._attempts.get(page, 0)
                    self._attempts[page] = n + 1
                if n < f.failures_per_page:
                    raise err

    def _read_page(self, request: AuthorizedReadRequest, cancel: CancellationToken) -> SyncPage:
        self.calls += 1
        q = request.query
        fp = self._fingerprint(request)
        offset, page = self._decode(q.cursor, fp)
        self._maybe_fault(page)
        cancel.raise_if_cancelled()
        records = [
            r
            for r in self.generate(request.context.scope, q.categories)
            if (q.start is None or r.interval.start.utc >= q.start) and (q.end is None or r.interval.start.utc < q.end)
        ]
        chunk = records[offset : offset + q.page_size]
        diagnostics: tuple[PageDiagnostic, ...] = ()
        if page in self._faults.malformed_on_pages and chunk:
            first = chunk[0]
            if isinstance(first, ActivityRecord):
                chunk[0] = first.validated_copy(avg_speed=measure(500, "m/s"))
                diagnostics = (PageDiagnostic(code="SYNTHETIC_MALFORMED_INJECTED"),)
        nxt = offset + len(chunk)
        complete = nxt >= len(records)
        return SyncPage(
            records=tuple(chunk),
            complete=complete,
            next_cursor=None if complete else self._encode(nxt, page + 1, fp),
            diagnostics=diagnostics,
        )
