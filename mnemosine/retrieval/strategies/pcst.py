from __future__ import annotations

import numpy as np
from pcst_fast import pcst_fast

from mnemosine.db.age import agtype_to_str, fetch_edges_between, khop_query
from mnemosine.db.vector import vector_search
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity, SubgraphRelation
from mnemosine.retrieval.strategies.base import RetrievalStrategy
from mnemosine.retrieval.strategies.khop import _parse_entity_rows

DEFAULT_EDGE_COST = 0.1


class PCSTStrategy(RetrievalStrategy):
    """Prize-Collecting Steiner Tree retrieval strategy.

    Assigns prizes (semantic similarity) to nodes and costs to edges,
    then finds the connected subgraph maximising prize minus cost.
    """

    async def retrieve(
        self,
        graph_id: str,
        seed_entities: list[SubgraphEntity],
        max_hops: int = 3,
        query_embedding: list[float] | None = None,
        **kwargs: object,
    ) -> Subgraph:
        """Retrieve a subgraph using Prize-Collecting Steiner Tree algorithm.

        Args:
            graph_id: UUID string of the knowledge graph.
            seed_entities: Starting entities for traversal.
            max_hops: Maximum number of hops to explore.
            query_embedding: Query embedding for semantic prize assignment.
            **kwargs: max_nodes (int, default 50) for maximum nodes to consider.

        Returns:
            Subgraph selected by PCST to maximise semantic relevance minus edge cost.
        """
        max_nodes_raw = kwargs.get("max_nodes", 50)
        max_nodes = int(max_nodes_raw) if isinstance(max_nodes_raw, (int, float, str)) else 50
        seed_ids = [e.id for e in seed_entities]

        # Step 1: Discover all nodes in the k-hop neighbourhood.
        khop_rows = await khop_query(graph_id, seed_ids, max_hops)
        entities = _parse_entity_rows(khop_rows, seed_entities)
        all_ids = list(entities.keys())

        # Step 2: Fetch all direct edges between discovered nodes.
        edge_rows = await fetch_edges_between(graph_id, all_ids)

        if not edge_rows:
            return Subgraph(entities=list(seed_entities), relations=[])

        # Step 3: Assign prizes from vector similarity.
        similarities: dict[str, float] = {}
        if query_embedding:
            nearby = await vector_search(graph_id, query_embedding, top_k=max_nodes)
            similarities = {
                str(r["entity_id"]): float(str(r["similarity"])) for r in nearby
            }

        # Step 4: Build an undirected simple graph for PCST (deduplicated edges).
        node_ids = all_ids
        node_index = {nid: i for i, nid in enumerate(node_ids)}
        prizes = np.array([similarities.get(nid, 0.0) for nid in node_ids], dtype=float)

        # Normalise edge direction so (a,b) and (b,a) are treated as the same
        # undirected edge; keep the first-seen relation type.
        edge_map: dict[tuple[int, int], str] = {}
        for row in edge_rows:
            from_id = agtype_to_str(row.get("from_id"))
            rel_type = agtype_to_str(row.get("rel_type")) or "related"
            to_id = agtype_to_str(row.get("to_id"))
            if not (from_id and to_id):
                continue
            a = node_index.get(from_id, -1)
            b = node_index.get(to_id, -1)
            if a < 0 or b < 0 or a == b:
                continue
            key = (min(a, b), max(a, b))
            if key not in edge_map:
                edge_map[key] = rel_type

        if not edge_map:
            return Subgraph(entities=list(seed_entities), relations=[])

        edge_list = list(edge_map.keys())
        edge_types = [edge_map[k] for k in edge_list]
        edges_arr = np.array(edge_list, dtype=np.int64)
        costs_arr = np.full(len(edge_list), DEFAULT_EDGE_COST, dtype=float)
        root = node_index.get(seed_ids[0], -1)

        selected_nodes, selected_edges = pcst_fast(
            edges_arr,
            prizes,
            costs_arr,
            root,
            1,
            "gw",
            0,
        )

        result_entities = [
            entities.get(
                node_ids[i],
                SubgraphEntity(id=node_ids[i], name=node_ids[i], class_="", properties={}),
            )
            for i in selected_nodes
        ]
        result_relations = [
            SubgraphRelation(
                relation=edge_types[i],
                from_id=node_ids[edge_list[i][0]],
                to_id=node_ids[edge_list[i][1]],
            )
            for i in selected_edges
        ]
        return Subgraph(entities=result_entities, relations=result_relations)
