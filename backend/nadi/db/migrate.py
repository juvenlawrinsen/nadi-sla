"""Apply the schema and curated targets atomically with python -m nadi.db.migrate."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from psycopg import ClientCursor, Connection, sql

from nadi.config import Settings
from nadi.probe.seeds import TARGETS, seed_targets

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


def month_bounds(dt: datetime) -> tuple[datetime, datetime]:
    if dt.utcoffset() is None:
        raise ValueError("Partition timestamps must be timezone-aware.")
    start = dt.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start, (start + timedelta(days=32)).replace(day=1)


def ensure_monthly_partition(conn: Connection, dt: datetime) -> str:
    start, end = month_bounds(dt)
    name = start.strftime("probe_results_%Y_%m")
    # PostgreSQL partition DDL needs literal bounds. ClientCursor binds both safely.
    statement = sql.SQL(
        "CREATE TABLE IF NOT EXISTS {} PARTITION OF probe_results FOR VALUES FROM (%s) TO (%s)"
    ).format(sql.Identifier(name))
    with ClientCursor(conn) as cur:
        cur.execute(statement, (start, end))
    return name


def migrate(conn: Connection) -> list[str]:
    with conn.transaction():
        conn.execute("SET LOCAL TIME ZONE 'UTC'")
        conn.execute(sql.SQL((SQL_DIR / "001_init.sql").read_text(encoding="utf-8")))
        current, following = month_bounds(datetime.now(timezone.utc))
        expected = [ensure_monthly_partition(conn, month) for month in (current, following)]
        conn.execute(sql.SQL((SQL_DIR / "002_views.sql").read_text(encoding="utf-8")))
        seed_targets(conn)

        partitions = conn.execute(
            "SELECT relid::regclass::text FROM pg_partition_tree(%s::regclass) "
            "WHERE isleaf ORDER BY relid::regclass::text",
            ("probe_results",),
        ).fetchall()
        targets = conn.execute(
            "SELECT count(*) FROM targets WHERE slug = ANY(%s)",
            ([target.slug for target in TARGETS],),
        ).fetchone()
        view = conn.execute(
            "SELECT ispopulated FROM pg_matviews WHERE schemaname = current_schema() "
            "AND matviewname = %s",
            ("mv_hourly_metrics",),
        ).fetchone()

        if not set(expected).issubset(row[0] for row in partitions):
            raise RuntimeError("Missing current or next monthly partition.")
        if not targets or targets[0] != len(TARGETS):
            raise RuntimeError("Missing curated targets.")
        if not view or not view[0]:
            raise RuntimeError("Missing or unpopulated hourly view.")
    return expected


def main() -> None:
    try:
        url = Settings().require_database_url()
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    with Connection.connect(url, connect_timeout=10) as conn:
        version = conn.info.server_version
        partitions = migrate(conn)
    print(f"PostgreSQL {version // 10000}.{version % 10000}: {len(TARGETS)} curated targets")
    print("Partitions:", ", ".join(partitions))
    print("mv_hourly_metrics populated")


if __name__ == "__main__":
    main()
