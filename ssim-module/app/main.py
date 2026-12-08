"""Standalone FastAPI app for testing the SSIM comparison endpoint."""

from fastapi import FastAPI

from app.routers.ssim_router import router as ssim_router

app = FastAPI(title="CargoGuard SSIM Service Prototype", version="0.1.0")
app.include_router(ssim_router)


@app.get("/")
def root() -> dict[str, str]:
    return {"status": "ok", "service": "CargoGuard SSIM Prototype"}
