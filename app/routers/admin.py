import logging
import os
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings
from app.db.postgres import db
from app.ingestion.runner import INGESTER_MAP, run_all_ingesters

logger = logging.getLogger(__name__)

admin_bearer = HTTPBearer(auto_error=False)

router = APIRouter(prefix="/v1/admin")


async def verify_admin_key(credentials: HTTPAuthorizationCredentials | None = Depends(admin_bearer)) -> None:
    key = settings.admin_api_key or os.getenv("ADMIN_API_KEY", "")
    if not key:
        raise HTTPException(status_code=503, detail="Admin API not configured (set ADMIN_API_KEY or FMP_ADMIN_API_KEY)")
    if credentials is None or credentials.credentials != key:
        raise HTTPException(status_code=401, detail="Invalid admin key")


_jobs: dict[str, dict[str, Any]] = {}


@router.post("/ingest")
async def trigger_ingestion(
    body: dict[str, Any] | None = None,
    background_tasks: BackgroundTasks = BackgroundTasks(),
    _: None = Depends(verify_admin_key),
) -> dict[str, Any]:
    requested_lists: list[str] | None = None
    if body and "lists" in body:
        requested_lists = body["lists"]
        unknown = [lid for lid in requested_lists if lid not in INGESTER_MAP]
        if unknown:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown list(s): {', '.join(unknown)}. Valid: {', '.join(INGESTER_MAP.keys())}",
            )

    job_id = str(uuid4())
    _jobs[job_id] = {
        "job_id": job_id,
        "status": "RUNNING",
        "lists": requested_lists or list(INGESTER_MAP.keys()),
        "results": None,
    }

    async def run_job(jid: str, lids: list[str] | None) -> None:
        try:
            results = await run_all_ingesters(lids)
            _jobs[jid]["results"] = results
            _jobs[jid]["status"] = "SUCCESS"
        except Exception as e:
            logger.error("ingestion job %s failed: %s", jid, e)
            _jobs[jid]["status"] = "FAILED"
            _jobs[jid]["error"] = str(e)

    background_tasks.add_task(run_job, job_id, requested_lists)

    return {
        "status": "started",
        "job_id": job_id,
        "lists": requested_lists or list(INGESTER_MAP.keys()),
    }


@router.get("/ingest/{job_id}")
async def get_ingestion_job(
    job_id: str,
    _: None = Depends(verify_admin_key),
) -> dict[str, Any]:
    job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job
