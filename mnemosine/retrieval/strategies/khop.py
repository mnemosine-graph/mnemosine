from __future__ import annotations

import json

from mnemosine.db.age import agtype_to_str, fetch_edges_between, khop_query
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
            Subgraph containing seed entities, their k-hop neighbours, and all
            direct edges between the discovered nodes.
        """
        seed_ids = [e.id for e in seed_entities]
        rows = await khop_query(graph_id, seed_ids, max_hops)
        entities = _parse_entity_rows(rows, seed_entities)

        edge_rows = await fetch_edges_between(graph_id, list(entities.keys()))
        relations = _parse_edge_rows(edge_rows)

        return Subgraph(entities=list(entities.values()), relations=relations)


def _parse_entity_rows(
    rows: list[dict[str, object]],
    seeds: list[SubgraphEntity],
) -> dict[str, SubgraphEntity]:
    """Build an entity map from k-hop query rows, seeded with known entities.

    Handles both the flat AGE vertex format ``{"id": "...", "name": "...", ...}``
    and the standard nested format
    ``{"id": <int>, "label": "...", "properties": {"id": "...", "name": "..."}}``.

    Args:
        rows: Raw AGE query rows with ``s`` and ``n`` columns.
        seeds: Already-known seed entities to include unconditionally.

    Returns:
        Dict mapping entity id → SubgraphEntity.
    """
    entities: dict[str, SubgraphEntity] = {e.id: e for e in seeds}

    for row in rows:
        for col in ("s", "n"):
            raw = row.get(col)
            if raw is None:
                continue
            try:
                data: dict[str, object] = json.loads(str(raw))
            except (json.JSONDecodeError, TypeError):
                continue

            # AGE standard format: properties nested under "properties" key.
            # Flat format (some AGE configs): properties at top level.
            props = data.get("properties")
            if isinstance(props, dict):
                eid = str(props.get("id", ""))
                name = str(props.get("name", eid))
                other_props = {k: v for k, v in props.items() if k not in ("id", "name")}
            else:
                eid = str(data.get("id", ""))
                name = str(data.get("name", eid))
                other_props = {
                    k: v for k, v in data.items() if k not in ("id", "name", "label")
                }

            if eid and eid not in entities:
                entities[eid] = SubgraphEntity(
                    id=eid,
                    name=name,
                    class_=str(data.get("label", "")),
                    properties=other_props,
                )

    return entities


def _parse_edge_rows(rows: list[dict[str, object]]) -> list[SubgraphRelation]:
    """Parse fetch_edges_between rows into deduplicated SubgraphRelation objects.

    Args:
        rows: Raw AGE query rows with ``from_id``, ``rel_type``, ``to_id`` columns.

    Returns:
        Deduplicated list of SubgraphRelation objects.
    """
    relations: list[SubgraphRelation] = []
    seen: set[tuple[str, str, str]] = set()

    for row in rows:
        from_id = agtype_to_str(row.get("from_id"))
        rel_type = agtype_to_str(row.get("rel_type"))
        to_id = agtype_to_str(row.get("to_id"))

        if not (from_id and rel_type and to_id):
            continue

        key = (from_id, rel_type, to_id)
        if key not in seen:
            seen.add(key)
            relations.append(SubgraphRelation(relation=rel_type, from_id=from_id, to_id=to_id))

    return relations
