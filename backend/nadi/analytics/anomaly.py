"""Use successful historical observations only, excluding the current sweep."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Literal

PHASES = ("dns", "tcp", "tls", "ttfb")
MIN_SAMPLES = 20


@dataclass(frozen=True)
class Sample:
    checked_at: datetime
    total_ms: float
    dns_ms: float
    tcp_ms: float
    tls_ms: float
    ttfb_ms: float

    def phases(self) -> tuple[float, float, float, float]:
        return self.dns_ms, self.tcp_ms, self.tls_ms, self.ttfb_ms


@dataclass(frozen=True)
class Detection:
    status: Literal["calibrating", "normal", "latency_spike"]
    baseline_median_ms: float | None = None
    modified_z_score: float | None = None
    dominant_phase: str | None = None
    baseline: str | None = None


def attribute_dominant_phase(observed: Sample, baseline: Sequence[Sample]) -> str:
    medians = [median(column) for column in zip(*(s.phases() for s in baseline), strict=True)]
    ratios = [
        (value - base) / max(base, 1.0)
        for value, base in zip(observed.phases(), medians, strict=True)
    ]
    return PHASES[ratios.index(max(ratios))]


def detect_latency_anomaly(observed: Sample, history: Sequence[Sample]) -> Detection:
    now = observed.checked_at.astimezone(timezone.utc)
    weekly = [s for s in history if now - timedelta(days=7) <= s.checked_at < now]
    baseline = [s for s in weekly if s.checked_at.astimezone(timezone.utc).hour == now.hour]
    source = "same_hour_7d"
    if len(baseline) < MIN_SAMPLES:
        baseline = [s for s in weekly if s.checked_at >= now - timedelta(days=1)]
        source = "rolling_24h"
    if len(baseline) < MIN_SAMPLES:
        return Detection("calibrating")
    center = median(s.total_ms for s in baseline)
    mad = median(abs(s.total_ms - center) for s in baseline)
    z = 0.6745 * (observed.total_ms - center) / max(mad, 5.0)
    if z >= 3.5 and observed.total_ms > 1.5 * center:
        return Detection(
            "latency_spike", center, z, attribute_dominant_phase(observed, baseline), source
        )
    return Detection("normal", center, z, baseline=source)


def warn_tls_expiry(days: int | None, now: datetime, previous: datetime | None) -> bool:
    return (
        days is not None
        and days <= 14
        and (previous is None or now - previous >= timedelta(days=1))
    )
