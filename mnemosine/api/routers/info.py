from __future__ import annotations

from fastapi import APIRouter, Depends

from mnemosine.api.deps import require_permission, resolve_role
from mnemosine.db.schema_queries import get_graph_schema

router = APIRouter(prefix="/graphs", tags=["info"])


@router.get(
    "/{graph_id}/info",
    dependencies=[Depends(require_permission("read"))],
)
async def graph_info(graph_id: str, role: str = Depends(resolve_role)) -> dict:
    """Return graph schema and the caller's effective role.

    Args:
        graph_id: UUID of the knowledge graph.
        role: Effective role of the caller, resolved automatically.

    Returns:
        Dict with role, entity_classes, relation_types and properties.
    """
    schema = await get_graph_schema(graph_id)
    return {"role": role, **schema}
