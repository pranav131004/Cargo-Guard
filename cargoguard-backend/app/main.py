
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import settings
from app.core.db_errors import describe, is_connection_error
from app.database import Base, engine
from app.routers import (
    auth,
    dashboard,
    history,
    scans,
    shipments,
    sensors,
    containers,
    lifecycle,
)


logger = logging.getLogger("cargoguard")


# Creates tables if they don't exist yet
# (in addition to running schema.sql manually).
# Without internet the API still starts: requests then answer 503 with the
# reason until the database can be reached again.
try:
    Base.metadata.create_all(bind=engine)
except DBAPIError as exc:
    if not is_connection_error(exc):
        raise
    logger.error("Database not reachable at startup: %s", describe(exc))
    print(f"WARNING: {describe(exc)} The API is starting anyway.")


app = FastAPI(
    title="CargoGuard API",
    version="0.1.0"
)


# ---------- CORS Configuration ----------

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    # The frontend on this computer under any port or as 127.0.0.1
    # (Vite moves to 5174 when 5173 is busy)
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Database unreachable -> 503 with the reason ----------

@app.exception_handler(DBAPIError)
async def database_error(request: Request, exc: DBAPIError):
    if not is_connection_error(exc):
        raise exc
    logger.error("Database error on %s %s: %s", request.method, request.url.path, describe(exc))
    return JSONResponse(status_code=503, content={"detail": describe(exc)})


# ---------- Register API Routers ----------

app.include_router(auth.router)
app.include_router(shipments.router)
app.include_router(scans.router)
app.include_router(dashboard.router)
app.include_router(history.router)
app.include_router(sensors.router)

# New container management router
app.include_router(containers.router)

# Shipment lifecycle: detection diff, sensor events, acknowledgements
app.include_router(lifecycle.router)
app.include_router(lifecycle.events_router)


# ---------- Root Endpoint ----------

@app.get("/")
def root():
    return {
        "status": "ok",
        "service": "CargoGuard API"
    }


@app.get("/health")
def health():
    """API and database status (no login needed; shows no data or secrets)."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"api": "ok", "database": "ok"}
    except DBAPIError as exc:
        return JSONResponse(status_code=503,
                            content={"api": "ok", "database": "unreachable", "detail": describe(exc)})
