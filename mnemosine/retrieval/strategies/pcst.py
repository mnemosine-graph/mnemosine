from __future__ import annotations

import numpy as np
from pcst_fast import pcst_fast

from mnemosine.db.age import age_execute
from mnemosine.db.vector import vector_search
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity, SubgraphRelation
from mnemosine.retrieval.strategies.base import RetrievalStrategy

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
        graph_name = f"graph_{graph_id.replace('-', '_')}"
        seed_ids = [e.id for e in seed_entities]
        seeds_str = ", ".join(f"'{s}'" for s in seed_ids)

        sql = f"""
            SELECT * FROM cypher('{graph_name}', $$
                MATCH (s)-[r*1..{max_hops}]-(n)
                WHERE s.id IN [{seeds_str}]
                RETURN s.id, type(r[0]), n.id, n.name
            $$) AS (src_id agtype, rel_type agtype, dst_id agtype, dst_name agtype)
        """
        rows = await age_execute(sql)

        if not rows:
            return Subgraph(entities=list(seed_entities), relations=[])

        similarities: dict[str, float] = {}
        if query_embedding:
            nearby = await vector_search(graph_id, query_embedding, top_k=max_nodes)
            similarities = {
                str(r["entity_id"]): float(str(r["similarity"])) for r in nearby
            }

        node_ids: list[str] = list(
            {str(r.get("src_id", "")).strip('"') for r in rows}
            | {str(r.get("dst_id", "")).strip('"') for r in rows}
        )
        node_index = {nid: i for i, nid in enumerate(node_ids)}

        prizes = np.array(
            [similarities.get(nid, 0.0) for nid in node_ids], dtype=float
        )

        edge_list: list[tuple[int, int]] = []
        costs: list[float] = []
        for r in rows:
            src = str(r.get("src_id", "")).strip('"')
            dst = str(r.get("dst_id", "")).strip('"')
            if src in node_index and dst in node_index:
                edge_list.append((node_index[src], node_index[dst]))
                costs.append(DEFAULT_EDGE_COST)

        if not edge_list:
            return Subgraph(entities=list(seed_entities), relations=[])

        edges_arr = np.array(edge_list, dtype=np.int64)
        costs_arr = np.array(costs, dtype=float)
        root = node_index.get(seed_ids[0], -1)

        selected_nodes, selected_edges = pcst_fast(
            edges_arr,
            prizes,
            costs_arr,
            root=root,
            num_clusters=1,
            pruning="gw",
            verbosity_level=0,
        )

        result_entities = [
            SubgraphEntity(id=node_ids[i], name=node_ids[i], class_="", properties={})
            for i in selected_nodes
        ]
        result_relations = [
            SubgraphRelation(
                relation="related",
                from_id=node_ids[edge_list[i][0]],
                to_id=node_ids[edge_list[i][1]],
            )
            for i in selected_edges
        ]
        return Subgraph(entities=result_entities, relations=result_relations)
