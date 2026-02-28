from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException

from mnemosine.api.deps import require_permission
from mnemosine.db.postgres import fetch_one
from mnemosine.exceptions import CypherValidationError
from mnemosine.models.query import (
    CypherQueryRequest,
    CypherQueryResponse,
    QueryRequest,
    QueryResponse,
)
from mnemosine.retrieval.cypher import execute_readonly_cypher
from mnemosine.retrieval.formatters.registry import formatter_registry
from mnemosine.retrieval.pipeline import run_retrieval

router = APIRouter(prefix="/graphs", tags=["query"])


@router.post(
    "/{graph_id}/query",
    response_model=QueryResponse,
    dependencies=[Depends(require_permission("read"))],
)
async def query_graph(
    graph_id: str,
    body: QueryRequest,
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

    llm_config = graph_row["llm_config"]
    if isinstance(llm_config, str):
        llm_config = json.loads(llm_config)
    return await run_retrieval(
        graph_id=graph_id,
        request=body,
        llm_config_dict=dict(llm_config),
    )


@router.get("/{graph_id}/query/formats", dependencies=[Depends(require_permission("read"))])
async def list_formats(
    graph_id: str,
) -> dict[str, list[str]]:
    """List available output formats for query results."""
    return {"formats": formatter_registry.list_formats()}


SUPPORTED_CYPHER_FORMATS = {"json", "text"}


@router.post(
    "/{graph_id}/query/cypher",
    response_model=CypherQueryResponse,
    dependencies=[Depends(require_permission("read"))],
)
async def cypher_query(
    graph_id: str,
    body: CypherQueryRequest,
) -> CypherQueryResponse:
    """Execute a read-only Cypher query against a knowledge graph."""
    if body.output_format not in SUPPORTED_CYPHER_FORMATS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Unsupported output_format '{body.output_format}' for Cypher queries. "
                f"Supported: {sorted(SUPPORTED_CYPHER_FORMATS)}"
            ),
        )

    try:
        result = await execute_readonly_cypher(
            graph_id=graph_id,
            cypher=body.cypher,
            output_format=body.output_format,
        )
    except CypherValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return CypherQueryResponse(
        rows=result["rows"],
        columns=result["columns"],
        count=result["count"],
        formatted=result.get("formatted"),
    )
