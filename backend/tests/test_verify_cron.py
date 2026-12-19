from datetime import datetime, timedelta, timezone

from scripts.verify_cron import INTERVAL, Run, audit

START = datetime(2026, 12, 18, 10, 45, tzinfo=timezone.utc)


def run(at: datetime, event: str = "schedule", conclusion: str = "success") -> Run:
    return Run(
        event=event,
        conclusion=conclusion,
        createdAt=at,
        startedAt=at + timedelta(seconds=1),
        updatedAt=at + timedelta(seconds=40),
    )


def test_one_complete_sweep_per_interval() -> None:
    slots = [START + i * INTERVAL for i in range(96)]
    runs = [run(t) for t in reversed(slots)]
    sweeps = [t + timedelta(seconds=40, milliseconds=250) for t in slots]
    result = audit(START, runs, sweeps)
    assert result.passed and result.matched == 96 and result.longest_gap == INTERVAL


def test_extra_runs_cannot_fill_a_missing_slot() -> None:
    slots = [START + i * INTERVAL for i in range(95)] + [START + timedelta(minutes=5)]
    result = audit(START, [run(t) for t in slots], [t + timedelta(seconds=10) for t in slots])
    assert result.successful == result.matched == 96
    assert result.duplicates == result.missing == 1
    assert not result.passed


def test_manual_runs_failures_and_window_boundaries() -> None:
    runs = [
        run(START - timedelta(seconds=1)),
        run(START, event="workflow_dispatch"),
        run(START + INTERVAL, conclusion="failure"),
        run(START + 96 * INTERVAL),
    ]
    result = audit(START, runs, [START + timedelta(seconds=12)])
    assert result.scheduled == 1 and result.missing == 95
    assert result.successful == result.matched == 0
    assert result.longest_gap is None and not result.passed


def test_green_job_needs_one_unambiguous_database_match() -> None:
    runs = [run(START), run(START + INTERVAL)]
    sweeps = [START + timedelta(seconds=n) for n in (10, 20)]
    result = audit(START, runs, sweeps)
    assert result.successful == 2 and result.matched == 0
    assert not result.passed
