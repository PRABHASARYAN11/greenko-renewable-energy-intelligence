"""Greenko Renewable Energy Intelligence Platform - FastAPI backend."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import ml_adapter
from app.database import SessionLocal, engine, init_db
from app.seed import seed_assets

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initialising SQLite database...")
    init_db()
    db = SessionLocal()
    try:
        seed_assets(db)
        logger.info("Seed assets ready.")
    finally:
        db.close()
    # Load the ML model once at startup so a missing artifact shows up here.
    status = ml_adapter.warm_up()
    logger.info("ML adapter status: %s", status)
    yield


app = FastAPI(
    title="Greenko Renewable Energy Intelligence Platform - Predictive Maintenance API",
    description=(
        "Prototype renewable-energy asset monitoring API. "
        "Stores sensor readings in SQLite, calls the ML engine contract "
        "`predict(sensor_payload) -> dict` when `ml_engine` is available, "
        "otherwise returns a clearly marked placeholder. "
        "This prototype is not endorsed by Greenko."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


from app.routers import (  # noqa: E402
    alerts_router,
    assets_router,
    overview_router,
    predictions_router,
    readings_router,
)

API_PREFIX = "/api"
app.include_router(assets_router, prefix=API_PREFIX)
app.include_router(readings_router, prefix=API_PREFIX)
app.include_router(predictions_router, prefix=API_PREFIX)
app.include_router(alerts_router, prefix=API_PREFIX)
app.include_router(overview_router, prefix=API_PREFIX)


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request: Request, exc: RequestValidationError):
    """Return clean 422 details for bad input.

    The default FastAPI handler echoes the rejected input. For raw JSON NaN or
    Infinity that echo cannot be serialized as JSON and becomes a 500 error, so
    only the field location, message and error type are returned here.
    """
    errors = []
    for error in exc.errors():
        errors.append(
            {
                "loc": [str(part) for part in error.get("loc", [])],
                "msg": str(error.get("msg", "Invalid value")),
                "type": str(error.get("type", "value_error")),
            }
        )
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception for %s %s", request.method, request.url)
    return JSONResponse(
        status_code=500,
        content={
            "type": "about:blank",
            "title": "Internal Server Error",
            # Do not leak SQL statements, file paths or stack details to clients.
            "detail": "Internal server error. Check the backend log for details.",
        },
    )


@app.get("/health", tags=["meta"])
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok", "version": app.version}
