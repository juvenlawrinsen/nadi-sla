"""Read-only PostgreSQL queries for the observatory."""

from datetime import datetime, timedelta, timezone

from psycopg import Connection
from psycopg.rows import dict_row

from nadi.analytics.incidents import Incident, Observation, render_postmortem_markdown
from nadi.analytics.sla import WINDOW_MINUTES, Window, calculate_sla
from nadi.api.schemas import (
    Bucket,
    Event,
    EventType,
    FilterStatus,
    Health,
    Overview,
    Phases,
    Summary,
    Target,
    TargetDetail,
)


def health(conn: Connection) -> Health:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            SELECT 'ok' AS database, count(*) AS active_targets,
                   (SELECT max(checked_at) FROM probe_results) AS last_sweep_at
            FROM targets WHERE is_active
        """)
        return Health.model_validate(cur.fetchone())


# Compute percentiles on the raw observations, never on a percentile of each hour.
METRICS = """
    SELECT t.id, t.slug, t.name, t.url, t.category, t.region_label,
           coalesce(t.slo_target,99.9)::float8 AS slo_target,
           grouping(t.id) AS is_global, count(p.is_up) AS total_probes,
           count(*) FILTER (WHERE p.is_up) AS up_probes,
           percentile_cont(0.50) WITHIN GROUP (ORDER BY p.total_ms) AS p50_ms,
           percentile_cont(0.95) WITHIN GROUP (ORDER BY p.total_ms) AS p95_ms,
           percentile_cont(0.99) WITHIN GROUP (ORDER BY p.total_ms) AS p99_ms,
           percentile_cont(0.50) WITHIN GROUP (ORDER BY p.dns_ms) AS dns_ms,
           percentile_cont(0.50) WITHIN GROUP (ORDER BY p.tcp_ms) AS tcp_ms,
           percentile_cont(0.50) WITHIN GROUP (ORDER BY p.tls_ms) AS tls_ms,
           percentile_cont(0.50) WITHIN GROUP (ORDER BY p.ttfb_ms) AS ttfb_ms
    FROM targets t LEFT JOIN probe_results p
      ON p.target_id=t.id AND p.checked_at >= %s AND p.checked_at <= %s
    WHERE t.is_active AND (%s::text IS NULL OR t.slug=%s)
    GROUP BY GROUPING SETS ((t.id,t.slug,t.name,t.url,t.category,t.region_label,t.slo_target),())
    ORDER BY t.id
"""
# Latest state is independent of the selected aggregate window.
RECENT = """
    WITH recent AS (
        SELECT t.id AS target_id, r.*,
               row_number() OVER (PARTITION BY t.id ORDER BY r.checked_at DESC, r.id DESC) AS rn,
               CASE WHEN NOT r.is_up THEN 'down'
                    WHEN EXISTS (
                        SELECT 1 FROM anomalies a WHERE a.target_id=t.id
                        AND a.detected_at=r.checked_at AND a.anomaly_type='latency_spike'
                    ) THEN 'degraded'
                    WHEN r.is_up THEN 'up' ELSE 'unknown' END AS status
        FROM targets t LEFT JOIN LATERAL (
            SELECT id, checked_at, is_up, status_code, error_type, dns_ms, tcp_ms, tls_ms,
                   ttfb_ms, total_ms, tls_days_remaining, tls_issuer
            FROM probe_results WHERE target_id=t.id
            ORDER BY checked_at DESC,id DESC LIMIT 24
        ) r ON TRUE
        WHERE t.is_active AND (%s::text IS NULL OR t.slug=%s)
    ), history AS (
        SELECT target_id,
               array_agg(status ORDER BY rn DESC) FILTER (WHERE checked_at IS NOT NULL) AS ticks,
               array_agg(total_ms ORDER BY rn DESC) FILTER (WHERE checked_at IS NOT NULL) AS spark
        FROM recent GROUP BY target_id
    )
    SELECT r.*, coalesce(h.ticks,'{}') AS last_24_ticks, coalesce(h.spark,'{}') AS sparkline_ms
    FROM recent r JOIN history h USING (target_id) WHERE rn=1
"""


def _metrics(
    conn: Connection, window: Window, now: datetime, slug: str | None = None
) -> tuple[list[Target], Summary, Phases]:
    since = now - timedelta(minutes=WINDOW_MINUTES[window])
    with conn.cursor(row_factory=dict_row) as cur:
        rows = cur.execute(METRICS, (since, now, slug, slug)).fetchall()
        latest = {r["target_id"]: r for r in cur.execute(RECENT, (slug, slug))}
        totals = rows.pop()  # The grand total has a null id and sorts last.
        targets = []
        for r in rows:
            sample = latest[r["id"]]
            sla = calculate_sla(r["total_probes"], r["up_probes"], window, r["slo_target"])
            data = {
                **r,
                **sample,
                "sla": sla,
                "latest_phases": Phases.model_validate(sample),
                "uptime_pct": sla.uptime_pct,
                "error_budget_remaining_pct": sla.error_budget_remaining_pct,
            }
            targets.append(Target.model_validate(data))
        outages = cur.execute(
            """
            SELECT count(*) FILTER (WHERE status='open') AS open_incidents,
                   avg(duration_seconds) FILTER (WHERE resolved_at >= %s) AS mttr_seconds
            FROM incidents i JOIN targets t ON t.id=i.target_id WHERE t.is_active
              AND (%s::text IS NULL OR t.slug=%s)
        """,
            (since, slug, slug),
        ).fetchone()
    assert outages is not None
    uptime = calculate_sla(totals["total_probes"], totals["up_probes"], window).uptime_pct
    summary = Summary.model_validate(
        {
            **totals,
            **outages,
            "active_targets": len(targets),
            "operational_targets": sum(t.status == "up" for t in targets),
            "last_sweep_at": max((t.checked_at for t in targets if t.checked_at), default=None),
            "uptime_pct": uptime,
        }
    )
    return targets, summary, Phases.model_validate(totals)


def overview(conn: Connection, window: Window) -> Overview:
    targets, summary, phases = _metrics(conn, window, datetime.now(timezone.utc))
    return Overview(window=window, targets=targets, summary=summary, phase_medians=phases)


def incidents_feed(
    conn: Connection,
    status: FilterStatus = "all",
    kind: EventType = "all",
    limit: int = 50,
    slug: str | None = None,
    since: datetime | None = None,
) -> list[Event]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            WITH events AS (
                SELECT id,target_id,'incident' AS type,started_at AS timestamp,status,severity,
                       resolved_at,duration_seconds,failure_count,dominant_error_type,
                       NULL AS anomaly_type,NULL AS dominant_phase,NULL::real AS observed_ms,
                       NULL::real AS baseline_median_ms,NULL::real AS modified_z_score,
                       NULL::jsonb AS details
                FROM incidents WHERE (%s::timestamptz IS NULL OR resolved_at IS NULL
                                        OR resolved_at >= %s)
                UNION ALL
                SELECT id,target_id,'anomaly',detected_at,NULL,NULL,NULL,NULL,NULL,NULL,
                       anomaly_type,dominant_phase,observed_ms,baseline_median_ms,
                       modified_z_score,details
                FROM anomalies WHERE (%s::timestamptz IS NULL OR detected_at >= %s)
            )
            SELECT e.*,t.name,t.slug FROM events e JOIN targets t ON t.id=e.target_id
            WHERE (%s='all' OR e.status=%s) AND (%s='all' OR e.type=%s)
              AND (%s::text IS NULL OR t.slug=%s)
            ORDER BY e.timestamp DESC, e.id DESC, e.type LIMIT %s
        """,
            (since, since, since, since, status, status, kind, kind, slug, slug, limit),
        )
        return [Event.model_validate(row) for row in cur]


def target_detail(conn: Connection, slug: str, window: Window) -> TargetDetail | None:
    now = datetime.now(timezone.utc)
    since = now - timedelta(minutes=WINDOW_MINUTES[window])
    targets, _, _ = _metrics(conn, window, now, slug)
    if not targets:
        return None
    # Recompute the boundary hours so the chart and the rolling SLA use
    # exactly the same samples. Only closed, entire hours come from the view.
    first_full = since.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    last_hour = now.replace(minute=0, second=0, microsecond=0)
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            WITH selected AS (SELECT id FROM targets WHERE slug=%s),
            hours AS (
                SELECT target_id,bucket_hour,total_probes,up_probes,p50_ms,p95_ms,p99_ms,
                       avg_dns_ms,avg_tcp_ms,avg_tls_ms,avg_ttfb_ms
                FROM mv_hourly_metrics
                WHERE target_id=(SELECT id FROM selected)
                  AND bucket_hour >= %s AND bucket_hour < %s
                UNION ALL
                SELECT target_id,date_trunc('hour',checked_at,'UTC') AS bucket_hour,
                       count(*),count(*) FILTER (WHERE is_up),
                       percentile_cont(0.50) WITHIN GROUP (ORDER BY total_ms),
                       percentile_cont(0.95) WITHIN GROUP (ORDER BY total_ms),
                       percentile_cont(0.99) WITHIN GROUP (ORDER BY total_ms),
                       avg(dns_ms),avg(tcp_ms),avg(tls_ms),avg(ttfb_ms)
                FROM probe_results WHERE target_id=(SELECT id FROM selected)
                  AND ((checked_at >= %s AND checked_at < %s) OR checked_at BETWEEN %s AND %s)
                GROUP BY target_id,bucket_hour
            )
            SELECT m.bucket_hour,m.total_probes,m.up_probes,m.p50_ms,m.p95_ms,m.p99_ms,
                   m.avg_dns_ms AS dns_ms,m.avg_tcp_ms AS tcp_ms,
                   m.avg_tls_ms AS tls_ms,m.avg_ttfb_ms AS ttfb_ms,
                   EXISTS (SELECT 1 FROM anomalies a WHERE a.target_id=m.target_id
                           AND a.detected_at BETWEEN %s AND %s
                           AND a.detected_at>=m.bucket_hour
                           AND a.detected_at<m.bucket_hour + interval '1 hour'
                           AND a.anomaly_type='latency_spike') AS latency_spike
            FROM hours m ORDER BY m.bucket_hour
        """,
            (slug, first_full, last_hour, since, first_full, last_hour, now, since, now),
        )
        buckets = [Bucket.model_validate(row) for row in cur]
    return TargetDetail(
        window=window,
        target=targets[0],
        series=buckets,
        incidents=incidents_feed(conn, kind="incident", slug=slug, since=since),
        anomalies=incidents_feed(conn, kind="anomaly", slug=slug, since=since),
    )


def postmortem_context(conn: Connection, incident_id: int) -> str | None:
    data = conn.execute(
        """
        SELECT t.name,i.target_id,i.started_at,i.failure_count,i.dominant_error_type,i.resolved_at
        FROM incidents i JOIN targets t ON t.id=i.target_id WHERE i.id=%s
    """,
        (incident_id,),
    ).fetchone()
    if data is None:
        return None
    name, target_id, *fields = data
    incident = Incident(*fields)
    rows = conn.execute(
        """
        SELECT checked_at,is_up,error_type,status_code,total_ms,dns_ms,tcp_ms,tls_ms,ttfb_ms
        FROM probe_results WHERE target_id=%s AND checked_at BETWEEN %s AND coalesce(%s,now())
        ORDER BY checked_at,id
    """,
        (target_id, incident.started_at, incident.resolved_at),
    )
    samples = [
        Observation(
            row[0],
            row[1],
            row[2],
            row[3],
            row[4],
            (row[5], row[6], row[7], row[8]) if None not in row[5:] else None,
        )
        for row in rows
    ]
    return render_postmortem_markdown(name, incident, samples)
