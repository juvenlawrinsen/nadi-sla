from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from nadi.analytics.anomaly import (
    Sample,
    attribute_dominant_phase,
    detect_latency_anomaly,
    warn_tls_expiry,
)
from nadi.analytics.incidents import (
    Observation,
    mttr_seconds,
    render_postmortem_markdown,
    transition,
)
from nadi.analytics.sla import calculate_sla

NOW = datetime(2026, 1, 4, 11, 0, tzinfo=timezone.utc)
BASE = Sample(NOW, 100, 10, 20, 20, 50)
SPIKE = replace(BASE, total_ms=200, dns_ms=110)
DAILY = [replace(BASE, checked_at=NOW - timedelta(minutes=15 * (i + 1))) for i in range(20)]


def test_cold_start_excludes_current_future_and_old() -> None:
    extra = [
        BASE,
        replace(BASE, checked_at=NOW + timedelta(days=1)),
        replace(BASE, checked_at=NOW - timedelta(days=8)),
    ]
    assert detect_latency_anomaly(SPIKE, DAILY[:19] + extra).status == "calibrating"


def test_flat_mad_floor_and_fallback() -> None:
    event = detect_latency_anomaly(SPIKE, DAILY)
    assert event.status == "latency_spike" and event.dominant_phase == "dns"
    assert event.baseline == "rolling_24h" and event.modified_z_score == pytest.approx(13.49)
    assert detect_latency_anomaly(replace(BASE, total_ms=150), DAILY).status == "normal"


def test_ratio_alone_insufficient() -> None:
    baseline = [replace(sample, total_ms=10) for sample in DAILY]
    assert detect_latency_anomaly(replace(BASE, total_ms=16), baseline).status == "normal"


def test_prefer_same_hour_utc() -> None:
    local = NOW.astimezone(timezone(timedelta(hours=7)))
    weekly = [
        replace(SPIKE, checked_at=local - timedelta(days=day) + timedelta(minutes=m))
        for day in range(2, 7)
        for m in (0, 15, 30, 45)
    ]
    event = detect_latency_anomaly(SPIKE, DAILY + weekly)
    assert event.baseline == "same_hour_7d" and event.status == "normal"
    assert event.baseline_median_ms == 200


@pytest.mark.parametrize("phase", ["dns", "tcp", "tls", "ttfb"])
def test_phase_attribution(phase: str) -> None:
    observed = replace(BASE, **{phase + "_ms": 300})
    assert attribute_dominant_phase(observed, DAILY) == phase


def test_tls_window() -> None:
    assert not warn_tls_expiry(None, NOW, None)
    assert not warn_tls_expiry(15, NOW, None)
    assert warn_tls_expiry(14, NOW, None)
    assert not warn_tls_expiry(7, NOW, NOW - timedelta(hours=23, minutes=59))
    assert warn_tls_expiry(7, NOW, NOW - timedelta(hours=24))


def test_flapping_and_postmortem() -> None:
    observations = [
        Observation(NOW + timedelta(minutes=i), up, "none" if up else "dns_error")
        for i, up in enumerate([False, True, False, False, True, False, True, True])
    ]
    active = None
    for i, obs in enumerate(observations):
        active = transition(active, observations[i - 1] if i else None, obs)
        if i < 3:
            assert active is None
        elif i < 7:
            assert active is not None and active.resolved_at is None
    assert active and active.started_at == observations[2].checked_at
    assert active.failure_count == 3 and active.duration_seconds == 300
    assert mttr_seconds([None, active.duration_seconds, 60]) == 180
    assert mttr_seconds([]) is None
    report = render_postmortem_markdown("Example", active, observations[2:])
    assert "300 s" in report and "dns_error (3)" in report and "## Timeline" in report


def test_error_budget() -> None:
    result = calculate_sla(2000, 1999, "30d")
    assert result.compliant and result.uptime_pct == 99.95
    assert result.error_budget_minutes == pytest.approx(43.2)
    assert result.error_budget_used_minutes == pytest.approx(21.6)
    assert result.error_budget_remaining_pct == pytest.approx(50)
    assert result.burn_rate == pytest.approx(0.5)
    assert calculate_sla(1000, 999, "24h").compliant


def test_exhausted_budget_and_empty() -> None:
    result = calculate_sla(100, 99, "7d")
    assert not result.compliant and result.burn_rate == pytest.approx(10)
    assert result.error_budget_remaining_pct == 0
    assert calculate_sla(0, 0, "24h").uptime_pct is None
    assert calculate_sla(1, 1, "24h", 100).burn_rate is None
    with pytest.raises(ValueError):
        calculate_sla(1, 2, "24h")
