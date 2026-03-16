from __future__ import annotations

import json
import os
import re
import uuid

import structlog
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile

from mnemosine.api.deps import check_permission, require_permission
from mnemosine.db.postgres import execute, fetch_all, fetch_one
from mnemosine.ingestion.pipeline import ingest_task

logger = structlog.get_logger()

router = APIRouter(tags=["ingestion"])

ALLOWED_EXTENSIONS = {".txt", ".md"}
MAX_FILE_SIZE = 50 * 1024 * 1024

RESERVED_METADATA_KEYS: frozenset[str] = frozenset({"id", "name", "_description"})


def _parse_and_normalize_metadata(raw: str) -> dict[str, list[str]]:
    """Parse, validate, and normalize a metadata JSON string.

    Args:
        raw: JSON string expected to be a dict[str, str | list[str]].

    Returns:
        Normalized metadata with all values as list[str].

    Raises:
        HTTPException: 422 for malformed JSON, wrong types, or reserved keys.
    """
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=422, detail="metadata must be a valid JSON object"
        ) from None

    if not isinstance(parsed, dict):
        raise HTTPException(status_code=422, detail="metadata must be a JSON object")

    normalized: dict[str, list[str]] = {}
    for key, value in parsed.items():
        if not re.fullmatch(r"[a-zA-Z0-9_]+", key):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"metadata key '{key}' contains invalid characters"
                    " (only alphanumeric and underscore allowed)"
                ),
            )
        if key in RESERVED_METADATA_KEYS:
            raise HTTPException(status_code=422, detail=f"metadata key '{key}' is reserved")
        if isinstance(value, str):
            normalized[key] = [value]
        elif isinstance(value, list) and all(isinstance(v, str) for v in value):
            normalized[key] = list(value)
        else:
            raise HTTPException(
                status_code=422,
                detail="metadata values must be strings or arrays of strings",
            )
    return normalized


@router.post(
    "/graphs/{graph_id}/ingest",
    status_code=202,
    dependencies=[Depends(require_permission("write"))],
)
async def ingest(
    graph_id: str,
    file: UploadFile = File(...),  # noqa: B008
    metadata: str = Form("{}"),  # noqa: B008
) -> dict[str, str]:
    """Start an asynchronous ingestion job from an uploaded file.

    Args:
        graph_id: UUID of the knowledge graph.
        file: Uploaded text file (.txt or .md).
        metadata: Optional JSON string with additional metadata.
            Keys must not be reserved ('id', 'name', '_description').
            Values must be strings or arrays of strings.

    Returns:
        Dict with the created job_id.

    Raises:
        HTTPException: 422 if file type is unsupported, file is empty,
            file exceeds size limit, file is not valid UTF-8, or metadata is invalid.
        HTTPException: 404 if graph not found.
    """
    safe_filename = os.path.basename(file.filename or "unknown")
    ext = os.path.splitext(safe_filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported file type '{ext}'. "
            f"Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=422, detail="File is empty")

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=422,
            detail=f"File exceeds maximum size of {MAX_FILE_SIZE} bytes",
        )

    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="File is not valid UTF-8 text") from None

    # Validate and normalize metadata before any DB writes.
    normalized_metadata = _parse_and_normalize_metadata(metadata)

    graph_row = await fetch_one(
        "SELECT llm_config FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if graph_row is None:
        raise HTTPException(status_code=404, detail="Graph not found")

    job_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.ingestion_jobs (id, graph_id, file_name) VALUES ($1, $2, $3)",
        job_id,
        graph_id,
        safe_filename,
    )
    llm_config = graph_row["llm_config"]
    if isinstance(llm_config, str):
        llm_config = json.loads(llm_config)
    ingest_task.delay(graph_id, text, dict(llm_config), job_id, normalized_metadata)
    logger.info(
        "ingestion.job_created",
        graph_id=graph_id,
        job_id=job_id,
        file_name=safe_filename,
    )
    return {"job_id": job_id}


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, x_api_key: str = Header()) -> dict[str, object]:
    """Get the status of an ingestion job. Requires write permission on the job's graph."""
    row = await fetch_one(
        """SELECT id, graph_id, status, created_at, completed_at, result, error
           FROM mnemosine_mgmt.ingestion_jobs WHERE id=$1""",
        job_id,
    )
    # Return 403 for non-existent jobs to avoid leaking job existence to unauthorized callers.
    if row is None:
        raise HTTPException(status_code=403, detail="Access denied")
    await check_permission(x_api_key, str(row["graph_id"]), "write")
    return dict(row)


@router.get(
    "/graphs/{graph_id}/jobs",
    dependencies=[Depends(require_permission("write"))],
)
async def list_jobs(graph_id: str) -> list[dict[str, object]]:
    """List all ingestion jobs for a graph, most recent first.

    Args:
        graph_id: UUID of the knowledge graph.

    Returns:
        List of job records ordered by created_at descending.
    """
    rows = await fetch_all(
        """SELECT id, graph_id, status, created_at, completed_at, result, error
           FROM mnemosine_mgmt.ingestion_jobs
           WHERE graph_id = $1
           ORDER BY created_at DESC""",
        graph_id,
    )
    return [dict(r) for r in rows]
