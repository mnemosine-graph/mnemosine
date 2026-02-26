from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from mnemosine.api.deps import validate_api_key
from mnemosine.db.postgres import fetch_one
from mnemosine.models.query import QueryRequest, QueryResponse
from mnemosine.retrieval.formatters.registry import formatter_registry
from mnemosine.retrieval.pipeline import run_retrieval

router = APIRouter(prefix="/graphs", tags=["query"])


@router.post("/{graph_id}/query", response_model=QueryResponse)
async def query_graph(
    graph_id: str,
    body: QueryRequest,
    _gid: str = Depends(validate_api_key),
) -> QueryResponse:
    """Query a knowledge graph using the specified retrieval strategy."""
    graph_row = await fetch_one(
        "SELECT llm_config FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if graph_row is None:
        raise HTTPException(status_code=404, detail="Graph not found")

    if body.output_format not in formatter_registry.list_formats():
        raise HTTPException(
            status_code=422,
            detail=(
                f"Unknown output_format '{body.output_format}'. "
                f"Available: {formatter_registry.list_formats()}"
            ),
        )

    return await run_retrieval(
        graph_id=graph_id,
        request=body,
        llm_config_dict=dict(graph_row["llm_config"]),
    )


@router.get("/{graph_id}/query/formats")
async def list_formats(
    graph_id: str, _gid: str = Depends(validate_api_key)
) -> dict[str, list[str]]:
    """List available output formats for query results."""
    return {"formats": formatter_registry.list_formats()}
