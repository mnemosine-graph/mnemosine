from __future__ import annotations

from mnemosine.db.vector import build_search_query


def test_build_search_query_returns_sql_and_params() -> None:
    sql, params = build_search_query(
        graph_id="uuid-123",
        embedding=[0.1, 0.2, 0.3],
        top_k=5,
    )
    assert "node_embeddings" in sql
    assert "uuid-123" in params
    assert 5 in params


def test_build_search_query_selects_entity_class() -> None:
    sql, _ = build_search_query(
        graph_id="uuid-123",
        embedding=[0.1, 0.2, 0.3],
        top_k=5,
    )
    assert "entity_class" in sql


def test_build_search_query_selects_description() -> None:
    sql, _ = build_search_query(
        graph_id="uuid-123",
        embedding=[0.1, 0.2, 0.3],
        top_k=5,
    )
    assert "description" in sql
