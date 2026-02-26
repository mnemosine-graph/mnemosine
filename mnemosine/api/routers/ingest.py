from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import check_permission, require_permission
from mnemosine.db.postgres import execute, fetch_one
from mnemosine.ingestion.pipeline import ingest_task

router = APIRouter(tags=["ingestion"])


class IngestRequest(BaseModel):
    text: str
    metadata: dict[str, object] = {}


@router.post(
    "/graphs/{graph_id}/ingest",
    status_code=202,
    dependencies=[Depends(require_permission("write"))],
)
async def ingest(graph_id: str, body: IngestRequest) -> dict[str, str]:
    """Start an asynchronous ingestion job. Requires write permission."""
    graph_row = await fetch_one(
        "SELECT llm_config FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if graph_row is None:
        raise HTTPException(status_code=404, detail="Graph not found")

    job_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.ingestion_jobs (id, graph_id) VALUES ($1, $2)",
        job_id,
        graph_id,
    )
    ingest_task.delay(graph_id, body.text, dict(graph_row["llm_config"]), job_id)
    return {"job_id": job_id}


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, x_api_key: str = Header()) -> dict[str, object]:
    """Get the status of an ingestion job. Requires write permission on the job's graph."""
    row = await fetch_one(
        """SELECT id, graph_id, status, created_at, completed_at, result, error
           FROM mnemosine_mgmt.ingestion_jobs WHERE id=$1""",
        job_id,
    )
    # Check permission before revealing whether the job exists to avoid information disclosure.
    # Unauthorized callers receive 403 regardless of whether the job ID is valid.
    graph_id = str(row["graph_id"]) if row is not None else ""
    await check_permission(x_api_key, graph_id, "write")
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return dict(row)
