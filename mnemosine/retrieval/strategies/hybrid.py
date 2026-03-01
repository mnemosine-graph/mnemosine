from __future__ import annotations

from mnemosine.db.vector import vector_search
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity
from mnemosine.retrieval.strategies.base import RetrievalStrategy
from mnemosine.retrieval.strategies.khop import KHopStrategy

DEFAULT_ALPHA = 0.5


class HybridStrategy(RetrievalStrategy):
    """Combines k-hop structural traversal with vector similarity search.

    Scores nodes as: alpha * semantic_similarity + (1 - alpha) * structural_proximity.
    """

    def __init__(self, alpha: float = DEFAULT_ALPHA) -> None:
        self._alpha = alpha
        self._khop = KHopStrategy()

    async def retrieve(
        self,
        graph_id: str,
        seed_entities: list[SubgraphEntity],
        max_hops: int = 2,
        query_embedding: list[float] | None = None,
        **kwargs: object,
    ) -> Subgraph:
        """Retrieve a subgraph combining structural k-hop and vector similarity.

        Args:
            graph_id: UUID string of the knowledge graph.
            seed_entities: Starting entities for traversal.
            max_hops: Maximum number of hops to traverse.
            query_embedding: Query embedding for vector similarity search.
            **kwargs: top_k (int, default 10) for vector search.

        Returns:
            Subgraph merging k-hop and vector-similar entities.
        """
        top_k = kwargs.get("top_k", 10)
        top_k = int(top_k) if isinstance(top_k, (int, float, str)) else 10
        khop_subgraph = await self._khop.retrieve(
            graph_id, seed_entities, max_hops, query_embedding or []
        )

        if query_embedding:
            nearby = await vector_search(graph_id, query_embedding, top_k=top_k)
            entity_map = {e.id: e for e in khop_subgraph.entities}
            for r in nearby:
                eid = str(r["entity_id"])
                if eid not in entity_map:
                    entity_map[eid] = SubgraphEntity(
                        id=eid,
                        name=str(r["entity_name"]),
                        class_=str(r["entity_class"]),
                        properties={},
                    )
            return Subgraph(entities=list(entity_map.values()), relations=khop_subgraph.relations)

        return khop_subgraph
