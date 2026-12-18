"""Pure two-failure / two-success transitions and incident reporting."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from statistics import mean


@dataclass(frozen=True)
class Observation:
    checked_at: datetime
    is_up: bool
    error_type: str
    status_code: int | None = None
    total_ms: float | None = None
    phases: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class Incident:
    started_at: datetime
    failure_count: int
    dominant_error_type: str
    resolved_at: datetime | None = None

    @property
    def duration_seconds(self) -> int | None:
        if self.resolved_at is None:
            return None
        return int((self.resolved_at - self.started_at).total_seconds())


def transition(
    active: Incident | None, previous: Observation | None, current: Observation
) -> Incident | None:
    if active is None:
        if not current.is_up and previous and not previous.is_up:
            return Incident(previous.checked_at, 2, current.error_type)
        return None
    if not current.is_up:
        return replace(active, failure_count=active.failure_count + 1)
    if previous and previous.is_up:
        return replace(active, resolved_at=current.checked_at)
    return active


def mttr_seconds(durations: Sequence[int | None]) -> float | None:
    resolved = [d for d in durations if d is not None]
    return mean(resolved) if resolved else None


def render_postmortem_markdown(
    name: str, incident: Incident, samples: Sequence[Observation]
) -> str:
    def stamp(t: datetime) -> str:
        return t.astimezone(timezone.utc).isoformat()

    errors = Counter(s.error_type for s in samples if not s.is_up)
    phases = [s.phases for s in samples if s.phases is not None]
    lines = [
        f"# {name} outage",
        "",
        "## Timeline",
        f"- Started at {stamp(incident.started_at)}",
        f"- Resolved at {stamp(incident.resolved_at)}" if incident.resolved_at else "- Still open",
        f"- Duration {incident.duration_seconds} s"
        if incident.resolved_at
        else "- Duration pending",
        f"- Failed probes {incident.failure_count}",
        "",
        "## Error distribution",
    ]
    lines.extend(f"- {error} ({count})" for error, count in errors.most_common())
    lines.extend(["", "## Mean phase latency"])
    if phases:
        for label, values in zip(
            ("DNS", "TCP", "TLS", "TTFB"), zip(*phases, strict=True), strict=True
        ):
            lines.append(f"- {label} {mean(values):.2f} ms")
    else:
        lines.append("No complete phase measurements.")
    lines.extend(
        [
            "",
            "## Probe samples",
            "",
            "| UTC | HTTP | Result | Total (ms) |",
            "| --- | --- | --- | --- |",
        ]
    )
    for s in samples:
        total = f"{s.total_ms:.2f}" if s.total_ms is not None else "-"
        lines.append(
            f"| {stamp(s.checked_at)} | {s.status_code or '-'} | "
            f"{'up' if s.is_up else s.error_type} | {total} |"
        )
    return "\n".join(lines) + "\n"
