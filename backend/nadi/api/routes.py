"""HTTP endpoints for the read model and authenticated manual sweep."""

import secrets
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from psycopg import Connection

from nadi.analytics.sla import Window
from nadi.api.schemas import (
    Benchmark,
    EventType,
    Feed,
    FilterStatus,
    Health,
    Overview,
    SweepReport,
    TargetDetail,
)
from nadi.config import Settings
from nadi.db import queries
from nadi.probe.runner import run_once

router = APIRouter(prefix="/api")
REPORT = Path(__file__).resolve().parents[2] / "benchmarks" / "latest.json"


def connection(request: Request) -> Iterator[Connection]:
    with request.app.state.pool.connection() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        yield conn


DB = Annotated[Connection, Depends(connection)]


@router.get("/health")
def health(conn: DB) -> Health:
    return queries.health(conn)


@router.get("/overview")
def overview(conn: DB, window: Window = "24h") -> Overview:
    return queries.overview(conn, window)


@router.get("/targets/{slug}")
def target_detail(conn: DB, slug: str, window: Window = "24h") -> TargetDetail:
    detail = queries.target_detail(conn, slug, window)
    if detail is None:
        raise HTTPException(404, "Target not found")
    return detail


@router.get("/incidents")
def incidents(
    conn: DB,
    status: FilterStatus = "all",
    kind: Annotated[EventType, Query(alias="type")] = "all",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Feed:
    return Feed(items=queries.incidents_feed(conn, status, kind, limit))


@router.get(
    "/incidents/{incident_id}/postmortem",
    response_class=Response,
    responses={200: {"content": {"text/markdown": {}}}},
)
def postmortem(conn: DB, incident_id: int) -> Response:
    markdown = queries.postmortem_context(conn, incident_id)
    if markdown is None:
        raise HTTPException(404, "Incident not found")
    return Response(content=markdown, media_type="text/markdown")


@router.get("/benchmarks")
def benchmarks() -> Benchmark:
    try:
        return Benchmark.model_validate_json(REPORT.read_bytes())
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Benchmark report unavailable") from exc


@router.post("/probe/run")
def probe_run(
    request: Request, x_admin_token: Annotated[str | None, Header()] = None
) -> SweepReport:
    if not x_admin_token:
        raise HTTPException(401, "Admin token required")
    settings: Settings = request.app.state.settings
    token = settings.admin_token
    if not token or not secrets.compare_digest(
        token.get_secret_value().encode(), x_admin_token.encode()
    ):
        raise HTTPException(403, "Invalid admin token")
    sweep = run_once(request.app.state.pool, settings)
    total = len(sweep.results)
    up = sum(r.is_up for _, r in sweep.results)
    return SweepReport(checked_at=sweep.checked_at, targets=total, up=up, down=total - up)
