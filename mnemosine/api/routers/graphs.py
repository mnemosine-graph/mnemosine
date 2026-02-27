from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import require_permission, validate_master_key
from mnemosine.db.age import create_graph, drop_graph
from mnemosine.db.postgres import execute, fetch_all, fetch_one
from mnemosine.models.graph import LLMConfig

router = APIRouter(prefix="/graphs", tags=["graphs"])


class CreateGraphRequest(BaseModel):
    name: str
    llm_config: LLMConfig

    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "medical-kg",
                "llm_config": {
                    "extraction": {
                        "provider": "openai",
                        "base_url": "https://api.openai.com/v1",
                        "model": "gpt-4o-mini",
                        "api_key": "sk-...",
                    },
                    "embedding": {
                        "provider": "openai",
                        "base_url": "https://api.openai.com/v1",
                        "model": "text-embedding-3-small",
                        "api_key": "sk-...",
                    },
                },
            }
        }
    }


@router.get("")
async def list_graphs(
    x_master_key: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
) -> list[dict[str, object]]:
    """List graphs. Master key → all graphs. API key → accessible graphs only."""
    from mnemosine.config import settings

    if x_master_key is not None:
        if x_master_key != settings.master_key:
            raise HTTPException(status_code=401, detail="Invalid master key")
        rows = await fetch_all(
            "SELECT id, name, created_at FROM mnemosine_mgmt.graphs ORDER BY created_at DESC"
        )
        return [dict(r) for r in rows]

    if x_api_key is not None:
        rows = await fetch_all(
            """
            SELECT DISTINCT g.id, g.name, g.created_at
            FROM mnemosine_mgmt.graphs g
            JOIN mnemosine_mgmt.role_bindings rb ON rb.graph_id = g.id
            WHERE rb.api_key = $1
            ORDER BY g.created_at DESC
            """,
            x_api_key,
        )
        return [dict(r) for r in rows]

    raise HTTPException(status_code=401, detail="Provide X-Master-Key or X-Api-Key")


@router.post("", status_code=201, dependencies=[Depends(validate_master_key)])
async def create_graph_endpoint(body: CreateGraphRequest) -> dict[str, str]:
    """Create a new knowledge graph."""
    graph_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.graphs (id, name, llm_config) VALUES ($1, $2, $3)",
        graph_id,
        body.name,
        json.dumps(body.llm_config.model_dump()),
    )
    await create_graph(graph_id)
    return {"graph_id": graph_id}


@router.get("/{graph_id}", dependencies=[Depends(require_permission("read"))])
async def get_graph(graph_id: str) -> dict[str, object]:
    """Get graph metadata. Requires read permission."""
    row = await fetch_one(
        "SELECT id, name, created_at FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Graph not found")
    return dict(row)


@router.delete("/{graph_id}", status_code=204, dependencies=[Depends(validate_master_key)])
async def delete_graph(graph_id: str) -> None:
    """Delete a graph and all its data."""
    await drop_graph(graph_id)
    await execute("DELETE FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id)
