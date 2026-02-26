from __future__ import annotations

import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import validate_api_key
from mnemosine.db.age import create_graph, drop_graph
from mnemosine.db.postgres import execute, fetch_one

router = APIRouter(prefix="/graphs", tags=["graphs"])


class CreateGraphRequest(BaseModel):
    name: str
    llm_config: dict[str, object]


@router.post("", status_code=201)
async def create_graph_endpoint(body: CreateGraphRequest) -> dict[str, str]:
    """Create a new knowledge graph and return its id and first API key."""
    graph_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.graphs (id, name, llm_config) VALUES ($1, $2, $3)",
        graph_id,
        body.name,
        body.llm_config,
    )
    await create_graph(graph_id)
    api_key = secrets.token_urlsafe(32)
    await execute(
        "INSERT INTO mnemosine_mgmt.api_keys (key, graph_id) VALUES ($1, $2)",
        api_key,
        graph_id,
    )
    return {"graph_id": graph_id, "api_key": api_key}


@router.get("/{graph_id}")
async def get_graph(
    graph_id: str, _gid: str = Depends(validate_api_key)
) -> dict[str, object]:
    """Get graph metadata."""
    row = await fetch_one(
        "SELECT id, name, created_at FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Graph not found")
    return dict(row)


@router.delete("/{graph_id}", status_code=204)
async def delete_graph(
    graph_id: str, _gid: str = Depends(validate_api_key)
) -> None:
    """Delete a graph and all its data."""
    await drop_graph(graph_id)
    await execute("DELETE FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id)


@router.post("/{graph_id}/api-keys", status_code=201)
async def create_api_key(
    graph_id: str, _gid: str = Depends(validate_api_key)
) -> dict[str, str]:
    """Generate a new API key for the graph."""
    key = secrets.token_urlsafe(32)
    await execute(
        "INSERT INTO mnemosine_mgmt.api_keys (key, graph_id) VALUES ($1, $2)",
        key,
        graph_id,
    )
    return {"key": key}


@router.delete("/{graph_id}/api-keys/{key}", status_code=204)
async def revoke_api_key(
    graph_id: str, key: str, _gid: str = Depends(validate_api_key)
) -> None:
    """Revoke an API key."""
    await execute(
        "DELETE FROM mnemosine_mgmt.api_keys WHERE key=$1 AND graph_id=$2",
        key,
        graph_id,
    )
