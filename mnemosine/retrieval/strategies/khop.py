from __future__ import annotations

import json

from mnemosine.db.age import age_execute
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity, SubgraphRelation
from mnemosine.retrieval.strategies.base import RetrievalStrategy


class KHopStrategy(RetrievalStrategy):
    """Retrieves a subgraph via k-hop traversal from seed entities."""

    async def retrieve(
        self,
        graph_id: str,
        seed_entities: list[SubgraphEntity],
        max_hops: int = 2,
        query_embedding: list[float] | None = None,
        **kwargs: object,
    ) -> Subgraph:
        """Retrieve a subgraph by traversing k hops from seed entities.

        Args:
            graph_id: UUID string of the knowledge graph.
            seed_entities: Starting entities for traversal.
            max_hops: Maximum number of hops to traverse.
            query_embedding: Unused in this strategy; included for interface compatibility.
            **kwargs: Additional unused parameters.

        Returns:
            Subgraph containing seed entities and their k-hop neighbors.
        """
        graph_name = f"graph_{graph_id.replace('-', '_')}"
        seed_ids = [e.id for e in seed_entities]
        seeds_str = ", ".join(f"'{s}'" for s in seed_ids)

        sql = f"""
            SELECT * FROM cypher('{graph_name}', $$
                MATCH (s)-[r*1..{max_hops}]-(n)
                WHERE s.id IN [{seeds_str}]
                RETURN s, r, n
            $$) AS (s agtype, r agtype, n agtype)
        """
        rows = await age_execute(sql)
        return _parse_rows(rows, seed_entities)


def _parse_rows(rows: list[dict[str, object]], seeds: list[SubgraphEntity]) -> Subgraph:
    entities: dict[str, SubgraphEntity] = {e.id: e for e in seeds}
    relations: list[SubgraphRelation] = []

    for row in rows:
        try:
            n_raw = row.get("n", "{}")
            n_data: dict[str, object] = json.loads(str(n_raw))
            if "id" in n_data:
                eid = str(n_data["id"])
                if eid not in entities:
                    entities[eid] = SubgraphEntity(
                        id=eid,
                        name=str(n_data.get("name", eid)),
                        class_=str(n_data.get("label", "")),
                        properties={
                            k: v
                            for k, v in n_data.items()
                            if k not in ("id", "name", "label")
                        },
                    )
        except (json.JSONDecodeError, TypeError):
            pass

    return Subgraph(entities=list(entities.values()), relations=relations)
