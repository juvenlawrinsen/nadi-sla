CREATE TABLE IF NOT EXISTS targets (
    id SERIAL PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    category TEXT NOT NULL,
    region_label TEXT NOT NULL,
    expected_status INT DEFAULT 200,
    request_headers JSONB DEFAULT '{}'::jsonb,
    slo_target NUMERIC(5,3) DEFAULT 99.900,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS probe_results (
    id BIGSERIAL,
    target_id INT NOT NULL REFERENCES targets(id),
    checked_at TIMESTAMPTZ NOT NULL,
    is_up BOOLEAN NOT NULL,
    status_code INT,
    dns_ms REAL,
    tcp_ms REAL,
    tls_ms REAL,
    ttfb_ms REAL,
    total_ms REAL,
    tls_days_remaining INT,
    tls_issuer TEXT,
    error_type TEXT NOT NULL DEFAULT 'none',
    error_message TEXT,
    probe_region TEXT NOT NULL DEFAULT 'github-us',
    PRIMARY KEY (id, checked_at)
) PARTITION BY RANGE (checked_at);

CREATE INDEX IF NOT EXISTS idx_probe_target_time
    ON probe_results (target_id, checked_at DESC);
CREATE INDEX IF NOT EXISTS idx_probe_checked_brin
    ON probe_results USING BRIN (checked_at);

CREATE TABLE IF NOT EXISTS incidents (
    id BIGSERIAL PRIMARY KEY,
    target_id INT NOT NULL REFERENCES targets(id),
    status TEXT NOT NULL CHECK (status IN ('open', 'resolved')),
    severity TEXT NOT NULL CHECK (severity IN ('degraded', 'down')),
    started_at TIMESTAMPTZ NOT NULL,
    resolved_at TIMESTAMPTZ,
    duration_seconds INT,
    dominant_error_type TEXT,
    failure_count INT NOT NULL DEFAULT 1,
    summary TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_incidents_one_open_per_target
    ON incidents (target_id) WHERE status = 'open';

CREATE TABLE IF NOT EXISTS anomalies (
    id BIGSERIAL PRIMARY KEY,
    target_id INT NOT NULL REFERENCES targets(id),
    detected_at TIMESTAMPTZ NOT NULL,
    anomaly_type TEXT NOT NULL CHECK (
        anomaly_type IN ('latency_spike', 'dns_anomaly', 'tls_anomaly', 'tls_expiry')
    ),
    observed_ms REAL,
    baseline_median_ms REAL,
    modified_z_score REAL,
    dominant_phase TEXT,
    details JSONB DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_anomalies_target_time
    ON anomalies (target_id, detected_at DESC);
