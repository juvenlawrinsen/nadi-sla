"""Persist the domain decisions in the same transaction as the sweep."""

from collections import defaultdict
from datetime import datetime, timedelta

from psycopg import Connection
from psycopg.types.json import Jsonb

from nadi.analytics.anomaly import Sample, detect_latency_anomaly, warn_tls_expiry
from nadi.analytics.incidents import Incident, Observation, transition
from nadi.probe.network import ProbeResult


def _update_incident(
    conn: Connection,
    target: int,
    active: Incident | None,
    previous: Observation | None,
    current: Observation,
) -> None:
    state = transition(active, previous, current)
    if state is None or state == active:
        return
    if active is None:
        conn.execute(
            """INSERT INTO incidents
                 (target_id, status, severity, started_at, failure_count, dominant_error_type)
               VALUES (%s, 'open', 'down', %s, %s, %s)""",
            (target, state.started_at, state.failure_count, state.dominant_error_type),
        )
    else:
        conn.execute(
            """UPDATE incidents SET failure_count = %s, resolved_at = %s,
                      duration_seconds = %s, status = %s,
                      dominant_error_type = (
                        SELECT error_type FROM probe_results
                        WHERE target_id = %s AND checked_at BETWEEN %s AND %s AND NOT is_up
                        GROUP BY error_type ORDER BY count(*) DESC, max(checked_at) DESC LIMIT 1
                      )
               WHERE target_id = %s AND status = 'open'""",
            (
                state.failure_count,
                state.resolved_at,
                state.duration_seconds,
                "resolved" if state.resolved_at else "open",
                target,
                state.started_at,
                current.checked_at,
                target,
            ),
        )


def evaluate_sweep(conn: Connection, now: datetime, results: dict[int, ProbeResult]) -> None:
    ids = list(results)
    previous = {
        row[0]: Observation(*row[1:])
        for row in conn.execute(
            """SELECT t.id, p.checked_at, p.is_up, p.error_type FROM targets t
           CROSS JOIN LATERAL (
             SELECT checked_at, is_up, error_type FROM probe_results
             WHERE target_id=t.id AND checked_at < %s ORDER BY checked_at DESC, id DESC LIMIT 1
           ) p WHERE t.id = ANY(%s)""",
            (now, ids),
        )
    }
    active = {
        row[0]: Incident(*row[1:])
        for row in conn.execute(
            """SELECT target_id, started_at, failure_count, dominant_error_type
           FROM incidents WHERE status='open' AND target_id = ANY(%s)""",
            (ids,),
        )
    }
    warnings: dict[int, datetime] = dict(
        conn.execute(
            """SELECT target_id, max(detected_at) FROM anomalies
           WHERE anomaly_type='tls_expiry' AND detected_at >= %s AND target_id = ANY(%s)
           GROUP BY target_id""",
            (now - timedelta(days=1), ids),
        ).fetchall()
    )
    history: dict[int, list[Sample]] = defaultdict(list)
    for row in conn.execute(
        """SELECT target_id, checked_at, total_ms, dns_ms, tcp_ms, tls_ms, ttfb_ms
           FROM probe_results WHERE is_up AND target_id = ANY(%s)
           AND checked_at >= %s AND checked_at < %s
           AND (checked_at >= %s OR extract(hour FROM checked_at AT TIME ZONE 'UTC') = %s)
           AND (total_ms,dns_ms,tcp_ms,tls_ms,ttfb_ms) IS NOT NULL""",
        (ids, now - timedelta(days=7), now, now - timedelta(days=1), now.hour),
    ):
        history[row[0]].append(Sample(*row[1:]))

    for target, r in results.items():
        current = Observation(now, r.is_up, r.error_type)
        _update_incident(conn, target, active.get(target), previous.get(target), current)
        if warn_tls_expiry(r.tls_days_remaining, now, warnings.get(target)):
            conn.execute(
                """INSERT INTO anomalies (target_id, detected_at, anomaly_type, details)
                   VALUES (%s,%s,'tls_expiry',%s)""",
                (
                    target,
                    now,
                    Jsonb({"days_remaining": r.tls_days_remaining, "issuer": r.tls_issuer}),
                ),
            )
        if not r.is_up or r.total_ms is None:
            continue
        observed = Sample(now, r.total_ms, r.dns_ms, r.tcp_ms, r.tls_ms, r.ttfb_ms)
        event = detect_latency_anomaly(observed, history[target])
        if event.status == "latency_spike":
            conn.execute(
                """INSERT INTO anomalies
                   (target_id,detected_at,anomaly_type,observed_ms,baseline_median_ms,
                    modified_z_score,dominant_phase,details)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    target,
                    now,
                    event.status,
                    r.total_ms,
                    event.baseline_median_ms,
                    event.modified_z_score,
                    event.dominant_phase,
                    Jsonb({"baseline": event.baseline}),
                ),
            )
