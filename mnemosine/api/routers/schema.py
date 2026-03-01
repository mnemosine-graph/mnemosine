from __future__ import annotations

from fastapi import APIRouter, Depends

from mnemosine.api.deps import require_permission
from mnemosine.db.schema_queries import get_graph_schema

router = APIRouter(prefix="/graphs", tags=["schema"])


@router.get(
    "/{graph_id}/schema",
    dependencies=[Depends(require_permission("read"))],
)
async def graph_schema(graph_id: str) -> dict:
    """Return entity classes, relation types and properties for Cypher autocomplete.

    Args:
        graph_id: UUID of the knowledge graph.

    Returns:
        Schema dict with entity_classes, relation_types and properties.
    """
    return await get_graph_schema(graph_id)
