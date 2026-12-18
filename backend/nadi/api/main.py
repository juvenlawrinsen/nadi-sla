"""Application lifecycle and safe HTTP error responses."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from nadi.api.routes import router
from nadi.config import Settings
from nadi.db.pool import open_pool


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status, content={"error": {"status": status, "message": message}}
    )


def create_app(settings: Settings) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with open_pool(settings) as pool:
            app.state.pool = pool
            app.state.settings = settings
            yield

    app = FastAPI(title="Nadi", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["X-Admin-Token"],
    )
    app.include_router(router)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return error(exc.status_code, exc.detail)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error(422, "Invalid request parameters")

    @app.exception_handler(psycopg.Error)
    async def database_error(request: Request, exc: psycopg.Error) -> JSONResponse:
        return error(503, "Database unavailable")

    return app


app = create_app(Settings())
