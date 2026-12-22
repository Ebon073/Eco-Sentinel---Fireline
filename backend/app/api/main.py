"""FastAPI application entry point for Eco Sentinel — The Fireline."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.config import REPO_ROOT

app = FastAPI(
    title="Eco Sentinel — The Fireline",
    description="Autonomous Wildfire Simulation & Containment Intelligence Platform API",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
app.include_router(router, prefix="/api")

DIST_DIR = REPO_ROOT / "frontend" / "dist"
if DIST_DIR.exists() and (DIST_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(DIST_DIR / "assets")), name="assets")


@app.get("/")
def root():
    index_file = DIST_DIR / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {
        "service": "Eco Sentinel — The Fireline API",
        "version": "1.1.0",
        "status": "ok",
        "docs": "/docs",
        "health": "/health",
        "experiments": "/experiments",
        "benchmarks": "/benchmarks",
    }
