"""Sample-based SLO accounting for a fixed observation window."""

from dataclasses import dataclass
from typing import Literal

Window = Literal["24h", "7d", "30d"]
WINDOW_MINUTES: dict[Window, int] = {"24h": 1440, "7d": 10080, "30d": 43200}


@dataclass(frozen=True)
class SLA:
    slo_target: float
    uptime_pct: float | None
    compliant: bool | None
    error_budget_minutes: float
    error_budget_used_minutes: float | None
    error_budget_remaining_minutes: float | None
    error_budget_remaining_pct: float | None
    burn_rate: float | None


def calculate_sla(total: int, up: int, window: Window, slo_target: float = 99.9) -> SLA:
    if not 0 <= up <= total or not 0 < slo_target <= 100:
        raise ValueError("Invalid probe counts or SLO")
    minutes = WINDOW_MINUTES[window]
    budget = minutes * (100 - slo_target) / 100
    if not total:
        return SLA(slo_target, None, None, budget, None, None, None, None)
    uptime = 100 * up / total
    used = minutes * (total - up) / total
    remaining = max(0.0, budget - used)
    return SLA(
        slo_target,
        uptime,
        uptime >= slo_target,
        budget,
        used,
        remaining,
        100 * remaining / budget if budget else None,
        used / budget if budget else None,
    )
