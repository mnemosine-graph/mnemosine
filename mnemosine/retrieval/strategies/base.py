from __future__ import annotations

from abc import ABC, abstractmethod

from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity


class RetrievalStrategy(ABC):
    """Base class for all retrieval strategies."""

    @abstractmethod
    async def retrieve(
        self,
        graph_id: str,
        seed_entities: list[SubgraphEntity],
        max_hops: int = 2,
        query_embedding: list[float] | None = None,
        **kwargs: object,
    ) -> Subgraph:
        """Retrieve a relevant subgraph given seed entities and a query.

        Args:
            graph_id: UUID string of the knowledge graph.
            seed_entities: Starting entities for traversal.
            max_hops: Maximum traversal depth.
            query_embedding: Embedding of the query for semantic scoring.
            **kwargs: Strategy-specific options.

        Returns:
            Retrieved subgraph.
        """
