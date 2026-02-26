from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import validate_api_key
from mnemosine.db.postgres import execute, fetch_one
from mnemosine.ingestion.pipeline import ingest_task

router = APIRouter(tags=["ingestion"])


class IngestRequest(BaseModel):
    text: str
    metadata: dict[str, object] = {}


@router.post("/graphs/{graph_id}/ingest", status_code=202)
async def ingest(
    graph_id: str,
    body: IngestRequest,
    _gid: str = Depends(validate_api_key),
) -> dict[str, str]:
    """Start an asynchronous ingestion job."""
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
async def get_job(
    job_id: str, _gid: str = Depends(validate_api_key)
) -> dict[str, object]:
    """Get the status of an ingestion job."""
    row = await fetch_one(
        """SELECT id, status, created_at, completed_at, result, error
           FROM mnemosine_mgmt.ingestion_jobs WHERE id=$1""",
        job_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return dict(row)
