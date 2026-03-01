from __future__ import annotations

import json

from mnemosine.db.age import _graph_name, age_execute


async def get_graph_schema(graph_id: str) -> dict:
    """Retrieve entity classes, relation types and properties from the graph.

    Args:
        graph_id: UUID of the knowledge graph.

    Returns:
        Dict with entity_classes, relation_types, and properties per class.
    """
    gn = _graph_name(graph_id)

    # Get all distinct vertex labels and their properties
    vertex_sql = (
        f"SELECT * FROM cypher('{gn}', $$ "
        "MATCH (n) RETURN labels(n) AS lbl, keys(n) AS props"
        " $$) AS (lbl agtype, props agtype)"
    )
    vertex_rows = await age_execute(vertex_sql)

    classes: dict[str, set[str]] = {}
    for row in vertex_rows:
        lbl_raw = str(row["lbl"]).removesuffix("::vertex").strip('"')
        props_raw = str(row["props"])
        try:
            labels = json.loads(lbl_raw)
            props = json.loads(props_raw)
        except (json.JSONDecodeError, TypeError):
            continue
        for label in labels:
            if label not in classes:
                classes[label] = set()
            classes[label].update(p for p in props if p not in ("id", "name"))

    # Get all distinct edge labels
    edge_sql = (
        f"SELECT * FROM cypher('{gn}', $$ "
        "MATCH ()-[r]->() RETURN DISTINCT type(r) AS rel"
        " $$) AS (rel agtype)"
    )
    edge_rows = await age_execute(edge_sql)

    relation_types: list[str] = []
    for row in edge_rows:
        rel = str(row["rel"]).strip('"')
        if rel:
            relation_types.append(rel)

    return {
        "entity_classes": sorted(classes.keys()),
        "relation_types": sorted(relation_types),
        "properties": {k: sorted(v) for k, v in classes.items()},
    }
