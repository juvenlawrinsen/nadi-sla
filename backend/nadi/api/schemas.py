"""Public contracts. Missing telemetry stays null until it is observed."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, JsonValue

from nadi.analytics.sla import SLA, Window

Status = Literal["up", "degraded", "down", "unknown"]
FilterStatus = Literal["open", "resolved", "all"]
EventType = Literal["all", "incident", "anomaly"]


class Health(BaseModel):
    database: Literal["ok"]
    active_targets: int
    last_sweep_at: datetime | None


class Phases(BaseModel):
    dns_ms: float | None
    tcp_ms: float | None
    tls_ms: float | None
    ttfb_ms: float | None


class Percentiles(BaseModel):
    p50_ms: float | None
    p95_ms: float | None
    p99_ms: float | None


class Target(Percentiles):
    slug: str
    name: str
    category: str
    url: str
    region_label: str
    status: Status
    checked_at: datetime | None
    status_code: int | None
    error_type: str | None
    total_ms: float | None
    latest_phases: Phases
    tls_days_remaining: int | None
    tls_issuer: str | None
    last_24_ticks: list[Status]
    sparkline_ms: list[float | None]
    uptime_pct: float | None
    error_budget_remaining_pct: float | None
    sla: SLA
    total_probes: int


class Summary(Percentiles):
    active_targets: int
    operational_targets: int
    total_probes: int
    uptime_pct: float | None
    open_incidents: int
    last_sweep_at: datetime | None
    mttr_seconds: float | None


class Overview(BaseModel):
    window: Window
    summary: Summary
    phase_medians: Phases
    targets: list[Target]


class Bucket(Phases, Percentiles):
    bucket_hour: datetime
    total_probes: int
    up_probes: int
    latency_spike: bool


class Event(BaseModel):
    id: int
    type: Literal["incident", "anomaly"]
    slug: str
    name: str
    timestamp: datetime
    status: Literal["open", "resolved"] | None
    severity: str | None = None
    duration_seconds: int | None = None
    resolved_at: datetime | None = None
    failure_count: int | None = None
    dominant_error_type: str | None = None
    anomaly_type: str | None = None
    dominant_phase: str | None = None
    observed_ms: float | None = None
    baseline_median_ms: float | None = None
    modified_z_score: float | None = None
    details: dict[str, JsonValue] | None = None


class Feed(BaseModel):
    items: list[Event]


class TargetDetail(BaseModel):
    window: Window
    target: Target
    series: list[Bucket]
    incidents: list[Event]
    anomalies: list[Event]


class SweepReport(BaseModel):
    checked_at: datetime
    targets: int
    up: int
    down: int


class Plan(BaseModel):
    execution_time_ms: float
    shared_hit_blocks: int
    shared_read_blocks: int
    plan: str


class Comparison(BaseModel):
    name: str
    before: Plan
    after: Plan
    speedup: float
    result_rows: int


class Benchmark(BaseModel):
    generated_at: datetime
    server_version: int
    rows: int
    targets: int
    start: datetime
    end: datetime
    runs: int
    view_build_ms: float
    method: str
    queries: list[Comparison]
