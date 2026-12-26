"""Day 1 health endpoint and structured logging."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response

structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.JSONRenderer(),
    ],
    logger_factory=structlog.PrintLoggerFactory(),
)
logger = structlog.get_logger(service="clauselens")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("service_started")
    yield


app = FastAPI(title="ClauseLens", lifespan=lifespan)


@app.middleware("http")
async def log_request(request: Request, call_next) -> Response:
    response = await call_next(request)
    route = request.scope.get("route")
    logger.info(
        "request_completed",
        method=request.method,
        route=getattr(route, "path", "unmatched"),
        status_code=response.status_code,
    )
    return response


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "clauselens"}
