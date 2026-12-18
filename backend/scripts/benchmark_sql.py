"""Time equivalent read queries on an isolated 30-day PostgreSQL dataset."""

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter
from typing import TypedDict

from psycopg import Connection, sql

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nadi.config import Settings
from nadi.db.migrate import ensure_monthly_partition, month_bounds

BACKEND = Path(__file__).resolve().parents[1]
OUTPUT = BACKEND / "benchmarks" / "latest.json"
ROWS = 250_000
RUNS = 3

GLOBAL = """
    SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY total_ms) AS p50_ms,
           percentile_cont(0.95) WITHIN GROUP (ORDER BY total_ms) AS p95_ms,
           percentile_cont(0.99) WITHIN GROUP (ORDER BY total_ms) AS p99_ms,
           100.0 * count(*) FILTER (WHERE is_up) / count(*) AS uptime_pct
    FROM flat WHERE checked_at >= %s AND checked_at < %s
"""
HOURLY = """
    SELECT date_trunc('hour', checked_at, 'UTC') AS bucket_hour,
           count(*), count(*) FILTER (WHERE is_up),
           percentile_cont(0.5) WITHIN GROUP (ORDER BY total_ms),
           percentile_cont(0.95) WITHIN GROUP (ORDER BY total_ms),
           percentile_cont(0.99) WITHIN GROUP (ORDER BY total_ms)
    FROM flat WHERE target_id = %s AND checked_at >= %s AND checked_at < %s
    GROUP BY bucket_hour ORDER BY bucket_hour
"""
FAILURES = """
    SELECT target_id, checked_at FROM (
        SELECT target_id, checked_at, is_up,
               lag(is_up) OVER (PARTITION BY target_id ORDER BY checked_at) AS was_up
        FROM flat WHERE checked_at < %s
    ) events
    WHERE checked_at >= %s AND was_up AND NOT is_up ORDER BY target_id, checked_at
"""
# Include the last observation preceding the window to catch a failure at the boundary.
RECENT = """
    WITH recent AS (
        SELECT target_id, checked_at, is_up FROM probe_results
        WHERE checked_at >= %s AND checked_at < %s
    ), changes AS (
        SELECT target_id, checked_at, is_up,
               lag(is_up) OVER (PARTITION BY target_id ORDER BY checked_at) AS was_up
        FROM (
            SELECT * FROM recent
            UNION ALL
            SELECT t.target_id, p.checked_at, p.is_up
            FROM (SELECT DISTINCT target_id FROM recent) t CROSS JOIN LATERAL (
                SELECT checked_at, is_up FROM probe_results
                WHERE target_id = t.target_id AND checked_at < %s
                ORDER BY checked_at DESC LIMIT 1
            ) p
        ) samples
    )
    SELECT target_id, checked_at FROM changes
    WHERE checked_at >= %s AND was_up AND NOT is_up ORDER BY target_id, checked_at
"""


class Plan(TypedDict):
    execution_time_ms: float
    shared_hit_blocks: int
    shared_read_blocks: int
    plan: str


def prepare(conn: Connection, start: datetime, end: datetime) -> None:
    # CREATE without IF NOT EXISTS protects any pre-existing schema.
    conn.execute("CREATE SCHEMA bench_nadi")
    conn.execute("SET LOCAL search_path TO bench_nadi")
    conn.execute("SET LOCAL TIME ZONE 'UTC'")
    conn.execute("""
        CREATE TABLE flat(
            target_id int NOT NULL, checked_at timestamptz NOT NULL, is_up boolean NOT NULL,
            status_code int, dns_ms real, tcp_ms real, tls_ms real, ttfb_ms real,
            total_ms real, error_type text, probe_region text
        )
    """)
    conn.execute("SELECT setseed(%s)", (0.42,))
    conn.execute(
        """
        INSERT INTO flat
        WITH points AS MATERIALIZED (
            SELECT 1 + mod(i, 20) AS target, %s::timestamptz +
                   (%s::interval * (i / 20) / 12500) AS stamp,
                   random() > 0.008 AS ok,
                   5 + 25*random() AS dns, 12 + 48*random() AS tcp,
                   20 + 75*random() AS tls,
                   25 + 5*mod(i,20) + 120*random()
                   + CASE WHEN random()<0.02 THEN 1000 ELSE 0 END AS ttfb
            FROM generate_series(0, %s) AS series(i)
        )
        SELECT target, stamp, ok, CASE WHEN ok THEN 200 ELSE 503 END,
               dns, tcp, tls, ttfb, dns+tcp+tls+ttfb,
               CASE WHEN ok THEN 'none' ELSE 'http_5xx' END, 'github-us'
        FROM points
    """,
        (start, end - start, ROWS - 1),
    )
    conn.execute("CREATE TABLE probe_results (LIKE flat) PARTITION BY RANGE (checked_at)")
    month = month_bounds(start)[0]
    while month < end:
        ensure_monthly_partition(conn, month)
        month = month_bounds(month)[1]
    conn.execute("INSERT INTO probe_results SELECT * FROM flat")
    conn.execute("CREATE INDEX ON probe_results (target_id,checked_at DESC)")
    conn.execute("CREATE INDEX ON probe_results USING brin (checked_at)")
    conn.execute("ANALYZE flat")
    conn.execute("ANALYZE probe_results")
    for table in ("flat", "probe_results"):
        counts = conn.execute(
            sql.SQL("SELECT count(*),count(DISTINCT target_id) FROM {}").format(
                sql.Identifier(table)
            )
        ).fetchone()
        if counts != (ROWS, 20):
            raise RuntimeError("Incomplete benchmark dataset")


def build_views(conn: Connection) -> float:
    started = perf_counter()
    conn.execute(sql.SQL((BACKEND / "sql/002_views.sql").read_text(encoding="utf-8")))
    # Percentiles cannot be recombined from hourly percentiles. The benchmark
    # snapshot covers exactly the same 30 days as flat, with no extra history.
    conn.execute("""
        CREATE MATERIALIZED VIEW mv_global_30d AS
        SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY total_ms) AS p50_ms,
               percentile_cont(0.95) WITHIN GROUP (ORDER BY total_ms) AS p95_ms,
               percentile_cont(0.99) WITHIN GROUP (ORDER BY total_ms) AS p99_ms,
               100.0 * count(*) FILTER (WHERE is_up) / count(*) AS uptime_pct
        FROM probe_results
    """)
    conn.execute("ANALYZE mv_hourly_metrics")
    conn.execute("ANALYZE mv_global_30d")
    return round((perf_counter() - started) * 1000, 3)


Query = tuple[str, tuple[object, ...]]


def explain(conn: Connection, query: Query) -> Plan:
    statement, args = query
    rows = conn.execute(sql.SQL("EXPLAIN (ANALYZE, BUFFERS) ") + sql.SQL(statement), args)
    plan = "\n".join(row[0] for row in rows)
    timing = re.search(r"Execution Time: ([\d.]+) ms", plan)
    buffers = re.search(r"Buffers: shared ([^,\n]+)", plan)
    if not timing or not buffers:
        raise RuntimeError("Unexpected PostgreSQL EXPLAIN output")
    blocks = dict(re.findall(r"(hit|read)=(\d+)", buffers[1]))
    return Plan(
        execution_time_ms=float(timing[1]),
        shared_hit_blocks=int(blocks.get("hit", 0)),
        shared_read_blocks=int(blocks.get("read", 0)),
        plan=plan,
    )


def compare(conn: Connection, name: str, before: Query, after: Query) -> dict[str, object]:
    expected = conn.execute(*before).fetchall()
    actual = conn.execute(*after).fetchall()
    if not expected or expected != actual:
        raise RuntimeError(f"{name} returned empty or different results")
    runs: dict[str, list[Plan]] = {"before": [], "after": []}
    for i in range(RUNS):
        pair = [("before", before), ("after", after)]
        for label, query in pair if i % 2 == 0 else reversed(pair):
            runs[label].append(explain(conn, query))
    old, new = (
        sorted(plans, key=lambda p: p["execution_time_ms"])[RUNS // 2] for plans in runs.values()
    )
    speedup = round(old["execution_time_ms"] / new["execution_time_ms"], 2)
    print(
        f"{name}: {old['execution_time_ms']} ms vs {new['execution_time_ms']} ms "
        f"({speedup}x), {len(expected)} identical rows"
    )
    return {
        "name": name,
        "before": old,
        "after": new,
        "speedup": speedup,
        "result_rows": len(expected),
    }


def main() -> None:
    now = datetime.now(timezone.utc)
    end = now.replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=30)
    week = end - timedelta(days=7)
    day = end - timedelta(days=1)
    with Connection.connect(Settings().require_database_url(), connect_timeout=10) as conn:
        # All DDL and data roll back together if a query or comparison fails.
        prepare(conn, start, end)
        build_ms = build_views(conn)
        comparisons = [
            compare(
                conn, "global_p95_30d", (GLOBAL, (start, end)), ("SELECT * FROM mv_global_30d", ())
            ),
            compare(
                conn,
                "target_hourly_rollup_7d",
                (HOURLY, (7, week, end)),
                (
                    """SELECT bucket_hour,total_probes,up_probes,p50_ms,p95_ms,p99_ms
                        FROM mv_hourly_metrics
                        WHERE target_id=%s AND bucket_hour >= %s AND bucket_hour < %s
                        ORDER BY bucket_hour""",
                    (7, week, end),
                ),
            ),
            compare(
                conn, "recent_failures_scan", (FAILURES, (end, day)), (RECENT, (day, end, day, day))
            ),
        ]
        conn.execute("DROP SCHEMA bench_nadi CASCADE")
        version = conn.info.server_version
    report = {
        "generated_at": now.isoformat(),
        "server_version": version,
        "rows": ROWS,
        "targets": 20,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "runs": RUNS,
        "view_build_ms": build_ms,
        "method": "Median warm read. Global uses a benchmark-only exact 30-day snapshot. "
        "Hourly uses mv_hourly_metrics. Failure transitions use indexed raw samples. "
        "View build time is separate and includes client round trips.",
        "queries": comparisons,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUTPUT.with_suffix(".tmp")
    temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temp.replace(OUTPUT)
    print(
        f"{ROWS} rows, {RUNS} runs, view build {build_ms} ms, schema removed, {OUTPUT.name} saved"
    )


if __name__ == "__main__":
    main()
