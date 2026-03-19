from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import get_current_user_optional, require_permission
from mnemosine.db.age import create_graph, drop_graph
from mnemosine.db.postgres import execute, fetch_all, fetch_one
from mnemosine.models.graph import LLMConfig
from mnemosine.models.user import User

router = APIRouter(prefix="/graphs", tags=["graphs"])


class CreateGraphRequest(BaseModel):
    name: str
    llm_config: LLMConfig | None = None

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


async def _get_user_limits(user_id: str) -> dict:
    """Fetch user limits row.

    Args:
        user_id: UUID string of the user.

    Returns:
        Dict with max_graphs, max_api_keys, max_ingestion_jobs_per_month.

    Raises:
        HTTPException: 404 if user limits not found.
    """
    row = await fetch_one(
        "SELECT max_graphs, max_api_keys, max_ingestion_jobs_per_month "
        "FROM mnemosine_mgmt.user_limits WHERE user_id = $1",
        user_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="User limits not found")
    return dict(row)


@router.get("")
async def list_graphs(
    x_master_key: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
    current_user: User | None = Depends(get_current_user_optional),  # noqa: B008
) -> list[dict]:
    """List graphs. Master key → all. JWT → owner's only. API key → accessible only.

    Args:
        x_master_key: Optional master key header.
        x_api_key: Optional API key header.
        current_user: Optional JWT-authenticated user.

    Returns:
        List of graph dicts.

    Raises:
        HTTPException: 401 if no valid authentication provided.
    """
    from mnemosine.config import settings

    if x_master_key is not None:
        if x_master_key != settings.master_key:
            raise HTTPException(status_code=401, detail="Invalid master key")
        rows = await fetch_all(
            "SELECT id, name, created_at FROM mnemosine_mgmt.graphs ORDER BY created_at DESC"
        )
        return [dict(r) for r in rows]

    if current_user is not None:
        rows = await fetch_all(
            "SELECT id, name, created_at FROM mnemosine_mgmt.graphs"
            " WHERE owner_id = $1 ORDER BY created_at DESC",
            str(current_user.id),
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

    raise HTTPException(
        status_code=401, detail="Provide X-Master-Key, X-Api-Key, or Bearer token"
    )


@router.post("", status_code=201)
async def create_graph_endpoint(
    body: CreateGraphRequest,
    x_master_key: str | None = Header(default=None),
    current_user: User | None = Depends(get_current_user_optional),  # noqa: B008
) -> dict:
    """Create a new knowledge graph.

    Args:
        body: Graph name and optional LLM config.
        x_master_key: Optional master key header.
        current_user: Optional JWT-authenticated user.

    Returns:
        Dict with graph_id.

    Raises:
        HTTPException: 401 if no valid auth.
        HTTPException: 400 if llm_config is required but not provided.
        HTTPException: 429 if user's graph limit is reached.
    """
    from mnemosine.config import settings

    owner_id: str | None = None

    if x_master_key is not None:
        if x_master_key != settings.master_key:
            raise HTTPException(status_code=401, detail="Invalid master key")
        # Master key: llm_config must be explicit
        if body.llm_config is None:
            raise HTTPException(status_code=400, detail="llm_config is required")
        llm_config = body.llm_config

    elif current_user is not None:
        user_id = str(current_user.id)
        owner_id = user_id

        # Enforce graph limit
        limits = await _get_user_limits(user_id)
        graphs_count = await fetch_all(
            "SELECT id FROM mnemosine_mgmt.graphs WHERE owner_id = $1", user_id
        )
        if len(graphs_count) >= limits["max_graphs"]:
            raise HTTPException(
                status_code=429,
                detail={
                    "error": "limit_exceeded",
                    "limit": "max_graphs",
                    "max": limits["max_graphs"],
                },
            )

        # Resolve llm_config: explicit > user default > error
        if body.llm_config is not None:
            llm_config = body.llm_config
        else:
            default_rows = await fetch_all(
                "SELECT llm_config FROM mnemosine_mgmt.user_llm_config WHERE user_id = $1",
                user_id,
            )
            if not default_rows:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "error": "llm_config_required",
                        "message": (
                            "Set a default LLM config via PUT /me/llm-config"
                            " or provide llm_config in the request body."
                        ),
                    },
                )
            raw = default_rows[0]["llm_config"]
            config_dict = raw if isinstance(raw, dict) else json.loads(raw)
            llm_config = LLMConfig(**config_dict)

    else:
        raise HTTPException(status_code=401, detail="Provide X-Master-Key or Bearer token")

    graph_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.graphs (id, name, llm_config, owner_id)"
        " VALUES ($1, $2, $3, $4)",
        graph_id,
        body.name,
        json.dumps(llm_config.model_dump()),
        owner_id,
    )
    await create_graph(graph_id)
    return {"graph_id": graph_id}


@router.get("/{graph_id}", dependencies=[Depends(require_permission("read"))])
async def get_graph(graph_id: str) -> dict:
    """Get graph metadata. Requires read permission.

    Args:
        graph_id: UUID of the graph.

    Returns:
        Graph metadata dict.

    Raises:
        HTTPException: 404 if graph not found.
    """
    row = await fetch_one(
        "SELECT id, name, created_at FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Graph not found")
    return dict(row)


@router.delete("/{graph_id}", status_code=204)
async def delete_graph(
    graph_id: str,
    x_master_key: str | None = Header(default=None),
    current_user: User | None = Depends(get_current_user_optional),  # noqa: B008
) -> None:
    """Delete a graph. Master key deletes any graph. JWT deletes own graphs only.

    Args:
        graph_id: UUID of the graph to delete.
        x_master_key: Optional master key.
        current_user: Optional JWT-authenticated user.

    Raises:
        HTTPException: 401 if no valid auth.
        HTTPException: 403 if JWT user doesn't own the graph.
        HTTPException: 404 if graph not found.
    """
    from mnemosine.config import settings

    if x_master_key is not None:
        if x_master_key != settings.master_key:
            raise HTTPException(status_code=401, detail="Invalid master key")
    elif current_user is not None:
        row = await fetch_one(
            "SELECT owner_id FROM mnemosine_mgmt.graphs WHERE id = $1", graph_id
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Graph not found")
        if str(row["owner_id"]) != str(current_user.id):
            raise HTTPException(status_code=403, detail="You do not own this graph")
    else:
        raise HTTPException(status_code=401, detail="Provide X-Master-Key or Bearer token")

    await drop_graph(graph_id)
    await execute("DELETE FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id)
