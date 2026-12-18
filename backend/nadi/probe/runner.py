"""Run one sweep or repeat locally at a fixed interval."""

import argparse
import asyncio
import time
from datetime import datetime, timezone
from typing import NamedTuple

from psycopg import Connection
from psycopg_pool import ConnectionPool

from nadi.config import Settings
from nadi.db.migrate import ensure_monthly_partition, month_bounds
from nadi.db.pool import open_pool
from nadi.probe.evaluate import evaluate_sweep
from nadi.probe.network import ProbeResult, probe_target


class Endpoint(NamedTuple):
    id: int
    slug: str
    url: str
    expected_status: int
    headers: dict[str, str]


class Sweep(NamedTuple):
    checked_at: datetime
    results: list[tuple[Endpoint, ProbeResult]]


async def measure(
    targets: list[Endpoint], settings: Settings
) -> list[tuple[Endpoint, ProbeResult]]:
    semaphore = asyncio.Semaphore(8)

    async def run(target: Endpoint) -> tuple[Endpoint, ProbeResult]:
        async with semaphore:
            result = await probe_target(
                target.url,
                expected_status=target.expected_status,
                headers=target.headers,
                settings=settings,
            )
            return target, result

    return list(await asyncio.gather(*(run(target) for target in targets)))


def save_sweep(conn: Connection, sweep: Sweep, region: str) -> None:
    for month in month_bounds(sweep.checked_at):
        ensure_monthly_partition(conn, month)
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO probe_results
              (target_id, checked_at, is_up, status_code, dns_ms, tcp_ms, tls_ms,
               ttfb_ms, total_ms, tls_days_remaining, tls_issuer, error_type,
               error_message, probe_region)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """,
            (
                (
                    t.id,
                    sweep.checked_at,
                    r.is_up,
                    r.status_code,
                    r.dns_ms,
                    r.tcp_ms,
                    r.tls_ms,
                    r.ttfb_ms,
                    r.total_ms,
                    r.tls_days_remaining,
                    r.tls_issuer,
                    r.error_type,
                    r.error_message,
                    region,
                )
                for t, r in sweep.results
            ),
        )
    evaluate_sweep(conn, sweep.checked_at, {t.id: r for t, r in sweep.results})
    conn.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY mv_hourly_metrics")


def run_once(pool: ConnectionPool[Connection], settings: Settings) -> Sweep:
    with pool.connection() as conn:
        targets = [
            Endpoint(*row)
            for row in conn.execute(
                """SELECT id, slug, url, coalesce(expected_status, 200),
                      coalesce(request_headers, '{}'::jsonb)
               FROM targets WHERE is_active ORDER BY id"""
            )
        ]
    results = asyncio.run(measure(targets, settings))
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (7439501,))
        sweep = Sweep(datetime.now(timezone.utc), results)
        save_sweep(conn, sweep, settings.probe_region)
    return sweep


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", action="store_true")
    mode.add_argument("--daemon", action="store_true")
    parser.add_argument("--interval", type=int, default=60)
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error("interval must be positive")
    settings = Settings()
    with open_pool(settings) as pool:
        while True:
            start = time.perf_counter()
            sweep = run_once(pool, settings)
            print(f"{sweep.checked_at.isoformat()} saved {len(sweep.results)} targets")
            print("Service              HTTP   dns_ms   tcp_ms   tls_ms  ttfb_ms  Result")
            for target, r in sweep.results:
                print(
                    f"{target.slug:20} {r.status_code or '-':>4} {r.dns_ms:8.2f}"
                    f" {r.tcp_ms:8.2f} {r.tls_ms:8.2f} {r.ttfb_ms:8.2f}  "
                    f"{'up' if r.is_up else r.error_type} {r.error_message or ''}"
                )
            if args.once:
                return
            time.sleep(max(0, args.interval - (time.perf_counter() - start)))


if __name__ == "__main__":
    main()
