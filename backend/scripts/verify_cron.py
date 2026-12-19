"""Compare a day of scheduled GitHub Actions runs with measurements in PostgreSQL."""

import argparse
import subprocess
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from psycopg import Connection
from pydantic import AwareDatetime, BaseModel, Field, TypeAdapter

from nadi.config import Settings
from nadi.probe.seeds import TARGETS

INTERVAL = timedelta(minutes=15)
DAY = timedelta(days=1)
SLOTS = DAY // INTERVAL


class Run(BaseModel):
    event: str
    conclusion: str | None
    created: AwareDatetime = Field(alias="createdAt")
    started: AwareDatetime | None = Field(alias="startedAt")
    updated: AwareDatetime = Field(alias="updatedAt")


class Audit(NamedTuple):
    scheduled: int
    successful: int
    missing: int
    duplicates: int
    matched: int
    longest_gap: timedelta | None

    @property
    def passed(self) -> bool:
        return self.missing == self.duplicates == 0 and self.matched == SLOTS


def audit(start: datetime, runs: list[Run], sweeps: list[datetime]) -> Audit:
    scheduled = [
        run for run in runs if run.event == "schedule" and start <= run.created < start + DAY
    ]
    slots = Counter((run.created - start) // INTERVAL for run in scheduled)
    successful = [run for run in scheduled if run.conclusion == "success"]
    matched: set[datetime] = set()
    for run in successful:
        # GitHub timestamps have second precision. Database timestamps include microseconds.
        begin = run.started or run.created
        end = run.updated + timedelta(seconds=1)
        candidates = [ts for ts in sweeps if begin <= ts < end]
        if len(candidates) == 1:
            matched.add(candidates[0])
    times = sorted(matched)
    return Audit(
        len(scheduled),
        len(successful),
        SLOTS - len(slots),
        len(scheduled) - len(slots),
        len(matched),
        max((b - a for a, b in zip(times, times[1:], strict=False)), default=None),
    )


def fetch_runs(start: datetime) -> list[Run]:
    result = subprocess.check_output(
        [
            "gh",
            "run",
            "list",
            "--workflow",
            "probe-cron.yml",
            "--event",
            "schedule",
            "--created",
            f"{start:%Y-%m-%dT%H:%M:%SZ}..{start + DAY:%Y-%m-%dT%H:%M:%SZ}",
            "--limit",
            "200",
            "--json",
            "event,conclusion,createdAt,startedAt,updatedAt",
        ],
        timeout=60,
    )
    return TypeAdapter(list[Run]).validate_json(result)


def complete_sweeps(start: datetime, end: datetime) -> list[datetime]:
    with Connection.connect(Settings().require_database_url(), connect_timeout=10) as conn:
        rows = conn.execute(
            """
            SELECT p.checked_at
            FROM probe_results p JOIN targets t ON t.id = p.target_id
            WHERE p.checked_at >= %s AND p.checked_at < %s AND p.probe_region = %s
              AND t.slug = ANY(%s)
            GROUP BY p.checked_at
            HAVING count(*) = %s AND count(DISTINCT t.slug) = %s
            """,
            (start, end, "github-us", [t.slug for t in TARGETS], len(TARGETS), len(TARGETS)),
        ).fetchall()
    return [row[0] for row in rows]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, help="First UTC slot, e.g. 2026-12-20T00:07Z")
    args = parser.parse_args()
    try:
        start = datetime.fromisoformat(args.start.replace("Z", "+00:00"))
    except ValueError:
        parser.error("Use an ISO 8601 timestamp with a time zone.")
    if start.tzinfo is None or start.second or start.microsecond:
        parser.error("Specify the first scheduled minute with a time zone.")
    start = start.astimezone(timezone.utc)
    if start + DAY > datetime.now(timezone.utc):
        parser.error("The 24-hour observation period has not ended.")
    runs = fetch_runs(start)
    # Include a final run that finished after the last slot ended.
    end = max((run.updated for run in runs), default=start + DAY) + timedelta(seconds=1)
    result = audit(start, runs, complete_sweeps(start, end))
    print(f"UTC window: {start.isoformat()} to {(start + DAY).isoformat()}")
    print(f"Scheduled: {result.scheduled}, successful: {result.successful}")
    print(f"Missing intervals: {result.missing}, extra runs: {result.duplicates}")
    print(f"Complete sweeps: {result.matched}/{SLOTS}, longest gap: {result.longest_gap}")
    if not result.passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
