"""Test the API against actual PostgreSQL, rolling back a private schema on exit."""

from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg import Connection, sql

from nadi.api import routes
from nadi.api.main import create_app
from nadi.config import Settings
from nadi.db.migrate import ensure_monthly_partition, migrate
from nadi.probe.network import ProbeResult
from nadi.probe.runner import Endpoint, Sweep, save_sweep


def populate(conn: Connection) -> None:
    # Keep the whole fixture within one closed UTC hour.
    now = datetime.now(timezone.utc).replace(minute=30, second=0, microsecond=0) - timedelta(
        hours=1
    )
    ensure_monthly_partition(conn, now - timedelta(hours=1))
    target = conn.execute("SELECT id FROM targets WHERE slug=%s", ("github-api",)).fetchone()
    assert target
    endpoint = Endpoint(target[0], "github-api", "https://api.github.com/zen", 200, {})
    conn.execute(
        """
        INSERT INTO probe_results
          (target_id, checked_at, is_up, dns_ms, tcp_ms, tls_ms, ttfb_ms, total_ms)
        SELECT %s, %s::timestamptz - n * interval '1 minute', TRUE, 10,20,20,50,100
        FROM generate_series(1,20) n
    """,
        (endpoint.id, now),
    )
    failure = ProbeResult(error_type="tcp_timeout")
    ok = ProbeResult(True, 200, 10, 20, 20, 50, 100, 12, "Test CA")
    spike = ProbeResult(True, 200, 110, 20, 20, 50, 200, 12, "Test CA")
    for i, result in enumerate((failure, failure, ok, ok, spike)):
        save_sweep(conn, Sweep(now + timedelta(minutes=i), [(endpoint, result)]), "integration")
        status = conn.execute("SELECT status FROM incidents").fetchall()
        assert status == [[], [("open",)], [("open",)], [("resolved",)], [("resolved",)]][i]


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    app = create_app(Settings(admin_token="integration-only"))
    with TestClient(app) as client, app.state.pool.connection() as conn:
        with conn.transaction(force_rollback=True):
            schema = sql.Identifier("nadi_test_" + uuid4().hex)
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
            conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(schema))
            migrate(conn)
            populate(conn)
            # Share the uncommitted transaction with FastAPI's synchronous handlers.
            app.dependency_overrides[routes.connection] = lambda: conn
            yield client


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["database"] == "ok" and body["active_targets"] == 16 and body["last_sweep_at"]


def test_health_recovers_after_idle_disconnect() -> None:
    app = create_app(Settings())
    with TestClient(app) as client:
        with app.state.pool.connection() as conn:
            assert not conn.closed
        # Simulate a disconnect while the only idle connection is in the pool.
        conn.close()
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["database"] == "ok"


@pytest.mark.parametrize("window", ["24h", "7d", "30d"])
def test_overview(client: TestClient, window: str) -> None:
    response = client.get("/api/overview", params={"window": window})
    assert response.status_code == 200
    data = response.json()
    assert data["window"] == window and data["summary"]["total_probes"] == 25
    assert data["summary"]["mttr_seconds"] == 180
    assert data["phase_medians"]["dns_ms"] == 10
    assert len(data["targets"]) == 16
    service = next(t for t in data["targets"] if t["slug"] == "github-api")
    assert service["uptime_pct"] == 92 and service["error_budget_remaining_pct"] == 0
    assert service["p50_ms"] == 100 and service["status"] == "degraded"
    assert len(service["last_24_ticks"]) == len(service["sparkline_ms"]) == 24
    assert service["last_24_ticks"][-5:] == ["down", "down", "up", "up", "degraded"]
    assert service["sparkline_ms"][-5:] == [None, None, 100, 100, 200]
    empty = next(t for t in data["targets"] if t["slug"] == "google-dns")
    assert (
        empty["status"] == "unknown" and empty["sparkline_ms"] == [] and empty["uptime_pct"] is None
    )


def test_detail(client: TestClient) -> None:
    response = client.get("/api/targets/github-api?window=7d")
    assert response.status_code == 200
    data = response.json()
    assert data["target"]["tls_issuer"] == "Test CA"
    assert sum(b["total_probes"] for b in data["series"]) == 25
    assert data["series"][-1]["latency_spike"]
    assert data["incidents"][0]["duration_seconds"] == 180
    assert [a["anomaly_type"] for a in data["anomalies"]] == ["latency_spike", "tls_expiry"]
    assert data["anomalies"][0]["dominant_phase"] == "dns"
    assert client.get("/api/targets/unknown").status_code == 404


def test_detail_partial_hour(client: TestClient) -> None:
    latest = client.get("/api/health").json()["last_sweep_at"]
    # Start the 24h window at minute 20. The first 10 observations are too old.
    boundary = datetime.fromisoformat(latest.replace("Z", "+00:00")) - timedelta(minutes=14)
    with patch("nadi.db.queries.datetime", wraps=datetime) as clock:
        clock.now.return_value = boundary + timedelta(days=1)
        body = client.get("/api/targets/github-api?window=24h").json()
    assert body["target"]["total_probes"] == 15
    assert [bucket["total_probes"] for bucket in body["series"]] == [15]


def test_feed_and_markdown(client: TestClient) -> None:
    assert len(client.get("/api/incidents").json()["items"]) == 3
    assert client.get("/api/incidents?status=open").json()["items"] == []
    anomalies = client.get("/api/incidents?type=anomaly&limit=1").json()["items"]
    assert len(anomalies) == 1 and anomalies[0]["type"] == "anomaly"
    items = client.get("/api/incidents?status=resolved&type=incident").json()["items"]
    assert len(items) == 1 and items[0]["failure_count"] == 2
    report = client.get(f"/api/incidents/{items[0]['id']}/postmortem")
    assert report.status_code == 200 and report.headers["content-type"].startswith("text/markdown")
    assert (
        "tcp_timeout (2)" in report.text and "180 s" in report.text and "GitHub API" in report.text
    )
    assert client.get("/api/incidents/999/postmortem").status_code == 404


@pytest.mark.parametrize("url", ["overview?window=1y", "incidents?status=x", "incidents?limit=0"])
def test_bad_parameters(client: TestClient, url: str) -> None:
    response = client.get("/api/" + url)
    assert response.status_code == 422 and response.json()["error"]["status"] == 422


def test_benchmarks(client: TestClient) -> None:
    response = client.get("/api/benchmarks")
    assert response.status_code == 200
    data = response.json()
    assert data["rows"] == 250000 and len(data["queries"]) == 3
    for q in data["queries"]:
        for side in ("before", "after"):
            result = q[side]
            assert "Execution Time:" in result["plan"] and result["execution_time_ms"] > 0
            # Sort spill I/O is reported as "temp read", separate from shared reads.
            line = next(s for s in result["plan"].splitlines() if "Buffers: shared" in s)
            shared = line.split("Buffers: shared ")[1].split(",")[0]
            counters = dict(part.split("=") for part in shared.split())
            assert result["shared_read_blocks"] == int(counters.get("read", "0"))
            assert result["shared_hit_blocks"] == int(counters.get("hit", "0"))


def test_probe_authentication(client: TestClient) -> None:
    # The actual network sweep is verified by the runner CLI. Don't send
    # external traffic or write measurements to the configured public schema here.
    with patch.object(
        routes, "run_once", return_value=Sweep(datetime.now(timezone.utc), [])
    ) as run:
        url = "/api/probe/run"
        assert client.post(url).status_code == 401
        assert client.post(url, headers={"X-Admin-Token": "wrong"}).status_code == 403
        run.assert_not_called()
        response = client.post(url, headers={"X-Admin-Token": "integration-only"})
        assert response.status_code == 200 and response.json()["targets"] == 0
        run.assert_called_once()
