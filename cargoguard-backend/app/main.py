from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.database import Base, engine
from app.routers import auth, dashboard, history, scans, shipments

# Creates tables if they don't exist yet (in addition to running schema.sql manually)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="CargoGuard API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(shipments.router)
app.include_router(scans.router)
app.include_router(dashboard.router)
app.include_router(history.router)


@app.get("/")
def root():
    return {"status": "ok", "service": "CargoGuard API"}
