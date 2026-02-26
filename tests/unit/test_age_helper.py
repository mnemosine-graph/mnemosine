from __future__ import annotations

from mnemosine.db.age import build_merge_edge_query, build_merge_entity_query


def test_build_merge_entity_query_contains_merge() -> None:
    sql, _ = build_merge_entity_query(
        graph_name="graph_abc",
        entity_id="person_mario",
        entity_class="Person",
        properties={"name": "Mario", "age": 30},
    )
    assert "MERGE" in sql
    assert "person_mario" in sql


def test_build_merge_edge_query_contains_relation() -> None:
    sql, _ = build_merge_edge_query(
        graph_name="graph_abc",
        from_id="person_mario",
        to_id="person_luigi",
        relation="knows",
    )
    assert "MERGE" in sql
    assert "knows" in sql
