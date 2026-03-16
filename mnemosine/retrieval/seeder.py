from __future__ import annotations

from mnemosine.db.vector import vector_search
from mnemosine.retrieval.formatters.base import SubgraphEntity


async def get_seed_entities(
    graph_id: str,
    query_embedding: list[float],
    top_k: int = 10,
    filters: dict[str, list[str]] | None = None,
) -> list[SubgraphEntity]:
    """Find the top-k most semantically similar entities to use as retrieval seeds.

    Args:
        graph_id: UUID string of the knowledge graph.
        query_embedding: Embedding of the query.
        top_k: Number of seed entities to return.
        filters: Optional metadata filters applied at the SQL level.

    Returns:
        List of SubgraphEntity objects ranked by similarity.
    """
    rows = await vector_search(graph_id, query_embedding, top_k=top_k, filters=filters)
    return [
        SubgraphEntity(
            id=str(r["entity_id"]),
            name=str(r["entity_name"]),
            class_=str(r["entity_class"]),
            properties={},
        )
        for r in rows
    ]
