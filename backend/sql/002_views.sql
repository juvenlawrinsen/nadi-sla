CREATE MATERIALIZED VIEW IF NOT EXISTS mv_hourly_metrics AS
SELECT
    target_id,
    date_trunc('hour', checked_at, 'UTC') AS bucket_hour,
    count(*) AS total_probes,
    count(*) FILTER (WHERE is_up) AS up_probes,
    percentile_cont(0.50) WITHIN GROUP (ORDER BY total_ms) AS p50_ms,
    percentile_cont(0.95) WITHIN GROUP (ORDER BY total_ms) AS p95_ms,
    percentile_cont(0.99) WITHIN GROUP (ORDER BY total_ms) AS p99_ms,
    avg(dns_ms) AS avg_dns_ms,
    avg(tcp_ms) AS avg_tcp_ms,
    avg(tls_ms) AS avg_tls_ms,
    avg(ttfb_ms) AS avg_ttfb_ms
FROM probe_results
GROUP BY target_id, bucket_hour;

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_hourly_metrics_target_hour
    ON mv_hourly_metrics (target_id, bucket_hour);
