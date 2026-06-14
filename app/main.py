from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

import json
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.middleware import RequestIDMiddleware
from app.api.routes import router
from app.config import settings
from app.db.postgres import db
from app.db.redis_client import redis_client
from app.ingestion.scheduler import start_scheduler, stop_scheduler
from app.routers.admin import router as admin_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_scheduler()
    yield
    stop_scheduler()
    await redis_client.disconnect()
    await db.disconnect()


app = FastAPI(
    title=settings.app_name,
    version=settings.engine_version,
    lifespan=lifespan,
    docs_url="/docs" if (settings.debug or settings.dev_mode) else None,
    redoc_url="/redoc" if (settings.debug or settings.dev_mode) else None,
)

app.add_middleware(RequestIDMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(",") if settings.cors_origins != "*" else ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router, prefix="/api")
app.include_router(admin_router, prefix="/api")

STATIC_DIR = os.path.join(os.path.dirname(__file__), "..", "static")
if os.path.isdir(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
async def serve_dashboard():
    html_path = Path(STATIC_DIR) / "dashboard.html"
    if not html_path.is_file():
        return HTMLResponse(content="<h1>dashboard.html not found</h1>", status_code=404)
    html = html_path.read_text(encoding="utf-8")
    config_script = f"""
<script>
window.FUZZYMATCH_API_BASE = {json.dumps(os.getenv('API_BASE_URL', 'http://localhost:8000'))};
window.FUZZYMATCH_AUTH_TOKEN = {json.dumps(os.getenv('DASHBOARD_AUTH_TOKEN', 'fmp-dashboard-token'))};
window.FUZZYMATCH_ENGINE_VERSION = {json.dumps(os.getenv('ENGINE_VERSION', 'fmp-1.4.2'))};
window.FUZZYMATCH_OPENSANCTIONS_ENABLED = {json.dumps("true" if os.getenv("OPENSANCTIONS_API_KEY") else "false")};
</script>
"""
    html = html.replace("</head>", config_script + "</head>")
    return HTMLResponse(content=html)


@app.get("/", include_in_schema=False)
async def root():
    return {"app": settings.app_name, "version": settings.engine_version, "docs": "/docs"}


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={
            "error_code": "INTERNAL_ERROR",
            "message": "An unexpected error occurred",
            "request_id": getattr(request.state, "request_id", None),
        },
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
    )
