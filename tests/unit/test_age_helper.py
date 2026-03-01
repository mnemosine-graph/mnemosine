from __future__ import annotations

from mnemosine.db.age import (
    build_fetch_nodes_query,
    build_merge_edge_query,
    build_merge_entity_query,
    parse_agtype_vertex,
)


def test_build_merge_entity_query_contains_merge() -> None:
    sql, _ = build_merge_entity_query(
        graph_name="graph_abc",
        entity_id="person_mario",
        entity_class="Person",
        properties={"name": "Mario", "age": 30},
    )
    assert "MERGE" in sql
    assert "person_mario" in sql


def test_build_fetch_nodes_query_contains_match_and_ids() -> None:
    sql, _ = build_fetch_nodes_query("graph_abc", ["person_mario", "person_luigi"])
    assert "MATCH" in sql
    assert "person_mario" in sql
    assert "person_luigi" in sql


def test_build_merge_edge_query_contains_relation() -> None:
    sql, _ = build_merge_edge_query(
        graph_name="graph_abc",
        from_id="person_mario",
        to_id="person_luigi",
        relation="knows",
    )
    assert "MERGE" in sql
    assert "knows" in sql


def test_parse_agtype_vertex_without_suffix() -> None:
    """Vertex JSON without ::vertex suffix must be parsed to a dict."""
    raw = '{"id": 1, "label": "Person", "properties": {"id": "person_mario", "name": "Mario"}}'
    result = parse_agtype_vertex(raw)
    assert isinstance(result, dict)
    assert result.get("label") == "Person"


def test_parse_agtype_vertex_with_suffix() -> None:
    """Vertex JSON with ::vertex AGE type suffix must be parsed correctly."""
    raw = (
        '{"id": 1, "label": "Person", "properties": {"id": "person_mario", "name": "Mario"}}'
        "::vertex"
    )
    result = parse_agtype_vertex(raw)
    assert result is not None
    assert result.get("label") == "Person"
    assert isinstance(result.get("properties"), dict)


def test_parse_agtype_vertex_returns_none_for_invalid() -> None:
    """Non-JSON / None input must return None without raising."""
    assert parse_agtype_vertex(None) is None
    assert parse_agtype_vertex("not-json::vertex") is None
