from __future__ import annotations

import pytest

from mnemosine.exceptions import CypherValidationError
from mnemosine.retrieval.cypher import (
    build_cypher_wrapper,
    deserialize_agtype_row,
    format_rows_as_text,
    parse_return_columns,
    validate_cypher_readonly,
)


class TestValidateCypherReadonly:
    """Tests for the read-only keyword blocklist validator."""

    def test_valid_match_return(self) -> None:
        validate_cypher_readonly("MATCH (n) RETURN n")

    def test_valid_with_where_and_limit(self) -> None:
        validate_cypher_readonly(
            "MATCH (n:Person)-[r]->(m) WHERE n.name = 'Mario' RETURN n, r, m LIMIT 10"
        )

    def test_rejects_create(self) -> None:
        with pytest.raises(CypherValidationError, match="CREATE"):
            validate_cypher_readonly("CREATE (n:Person {name: 'Mario'}) RETURN n")

    def test_rejects_merge(self) -> None:
        with pytest.raises(CypherValidationError, match="MERGE"):
            validate_cypher_readonly("MERGE (n:Person {id: 'p1'}) RETURN n")

    def test_rejects_set(self) -> None:
        with pytest.raises(CypherValidationError, match="SET"):
            validate_cypher_readonly("MATCH (n) SET n.name = 'X' RETURN n")

    def test_rejects_delete(self) -> None:
        with pytest.raises(CypherValidationError, match="DELETE"):
            validate_cypher_readonly("MATCH (n) DELETE n")

    def test_rejects_detach(self) -> None:
        with pytest.raises(CypherValidationError, match="DETACH"):
            validate_cypher_readonly("MATCH (n) DETACH DELETE n")

    def test_rejects_remove(self) -> None:
        with pytest.raises(CypherValidationError, match="REMOVE"):
            validate_cypher_readonly("MATCH (n) REMOVE n.name RETURN n")

    def test_rejects_drop(self) -> None:
        with pytest.raises(CypherValidationError, match="DROP"):
            validate_cypher_readonly("DROP GRAPH my_graph")

    def test_rejects_call(self) -> None:
        with pytest.raises(CypherValidationError, match="CALL"):
            validate_cypher_readonly("CALL db.labels() YIELD label RETURN label")

    def test_keyword_inside_string_not_blocked(self) -> None:
        validate_cypher_readonly("MATCH (n) WHERE n.desc = 'DELETE this file' RETURN n")

    def test_keyword_inside_double_quoted_string_not_blocked(self) -> None:
        validate_cypher_readonly('MATCH (n) WHERE n.desc = "MERGE these records" RETURN n')

    def test_rejects_missing_return(self) -> None:
        with pytest.raises(CypherValidationError, match="RETURN"):
            validate_cypher_readonly("MATCH (n)-[r]->(m)")

    def test_rejects_return_star(self) -> None:
        with pytest.raises(CypherValidationError, match="RETURN \\*"):
            validate_cypher_readonly("MATCH (n) RETURN *")

    def test_case_insensitive_rejection(self) -> None:
        with pytest.raises(CypherValidationError, match="CREATE"):
            validate_cypher_readonly("create (n:Person {name: 'X'}) RETURN n")

    def test_keyword_as_substring_not_blocked(self) -> None:
        validate_cypher_readonly("MATCH (n) WHERE n.dataset = 'foo' RETURN n")

    def test_rejects_empty_string(self) -> None:
        with pytest.raises(CypherValidationError, match="RETURN"):
            validate_cypher_readonly("")

    def test_rejects_whitespace_only(self) -> None:
        with pytest.raises(CypherValidationError, match="RETURN"):
            validate_cypher_readonly("   ")


class TestParseReturnColumns:
    """Tests for the RETURN clause column-name parser."""

    def test_single_identifier(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN n") == ["n"]

    def test_multiple_identifiers(self) -> None:
        assert parse_return_columns("MATCH (n)-[r]->(m) RETURN n, r, m") == ["n", "r", "m"]

    def test_property_access(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN n.id, n.name") == ["id", "name"]

    def test_alias_with_as(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN n.name AS nome") == ["nome"]

    def test_function_with_alias(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN count(n) AS cnt") == ["cnt"]

    def test_function_without_alias_gets_fallback(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN type(r)") == ["col_0"]

    def test_mixed_expressions(self) -> None:
        cols = parse_return_columns("MATCH (n)-[r]->(m) RETURN n, r.weight AS w, type(r), m.name")
        assert cols == ["n", "w", "col_2", "name"]

    def test_case_insensitive_return(self) -> None:
        assert parse_return_columns("match (n) return n") == ["n"]

    def test_case_insensitive_as(self) -> None:
        assert parse_return_columns("MATCH (n) RETURN n.name as nome") == ["nome"]

    def test_uses_last_return(self) -> None:
        cypher = "MATCH (n) WHERE n.name = 'RETURN value' RETURN n.id"
        assert parse_return_columns(cypher) == ["id"]

    def test_with_limit_and_order(self) -> None:
        cols = parse_return_columns("MATCH (n) RETURN n, n.age ORDER BY n.age LIMIT 5")
        assert cols == ["n", "age"]

    def test_function_with_multiple_args(self) -> None:
        cols = parse_return_columns("MATCH p = (a)-[*]->(b) RETURN coalesce(a.name, a.id) AS label")
        assert cols == ["label"]

    def test_return_distinct(self) -> None:
        assert parse_return_columns("MATCH (n)-[r]->(m) RETURN DISTINCT n, r, m") == ["n", "r", "m"]

    def test_rejects_empty_return_clause(self) -> None:
        with pytest.raises(CypherValidationError, match="no columns"):
            parse_return_columns("MATCH (n) RETURN")


class TestBuildCypherWrapper:
    """Tests for AGE SQL wrapper generation."""

    def test_basic_wrapper(self) -> None:
        sql = build_cypher_wrapper("graph_abc", "MATCH (n) RETURN n", ["n"])
        assert "cypher('graph_abc'" in sql
        assert "MATCH (n) RETURN n" in sql
        assert "AS (n agtype)" in sql

    def test_multiple_columns(self) -> None:
        sql = build_cypher_wrapper(
            "graph_abc", "MATCH (n)-[r]->(m) RETURN n, r, m", ["n", "r", "m"]
        )
        assert "AS (n agtype, r agtype, m agtype)" in sql


class TestDeserializeAgtypeRow:
    """Tests for agtype row deserialization."""

    def test_json_object(self) -> None:
        row = {"n": '{"id": "person_1", "name": "Mario"}'}
        result = deserialize_agtype_row(row)
        assert result == {"n": {"id": "person_1", "name": "Mario"}}

    def test_json_string_scalar(self) -> None:
        row = {"name": '"Mario"'}
        result = deserialize_agtype_row(row)
        assert result == {"name": "Mario"}

    def test_json_number(self) -> None:
        row = {"cnt": "42"}
        result = deserialize_agtype_row(row)
        assert result == {"cnt": 42}

    def test_non_json_passthrough(self) -> None:
        row = {"val": "not-json{"}
        result = deserialize_agtype_row(row)
        assert result == {"val": "not-json{"}

    def test_none_value(self) -> None:
        row = {"n": None}
        result = deserialize_agtype_row(row)
        assert result == {"n": None}

    def test_agtype_vertex_suffix(self) -> None:
        row = {"n": '{"id": 1, "label": "Person", "properties": {"name": "Mario"}}::vertex'}
        result = deserialize_agtype_row(row)
        assert result["n"]["label"] == "Person"

    def test_path_with_inner_suffixes(self) -> None:
        raw_path = (
            '[{"id": 1, "label": "Paziente", "properties": {"name": "Giulia"}}::vertex, '
            '{"id": 2, "label": "visitato_da", "end_id": 3, '
            '"start_id": 1, "properties": {}}::edge, '
            '{"id": 3, "label": "Medico", "properties": {"name": "Dott. Rossi"}}::vertex]::path'
        )
        row = {"r": raw_path}
        result = deserialize_agtype_row(row)
        assert isinstance(result["r"], list)
        assert len(result["r"]) == 3
        assert result["r"][0]["label"] == "Paziente"
        assert result["r"][1]["label"] == "visitato_da"


class TestFormatRowsAsText:
    """Tests for the ASCII table formatter."""

    def test_empty_rows(self) -> None:
        result = format_rows_as_text([], ["n", "r"])
        assert "n" in result
        assert "r" in result

    def test_single_row(self) -> None:
        rows = [{"name": "Mario", "age": 30}]
        result = format_rows_as_text(rows, ["name", "age"])
        assert "Mario" in result
        assert "30" in result

    def test_column_headers_present(self) -> None:
        rows = [{"a": 1}]
        result = format_rows_as_text(rows, ["a"])
        lines = result.strip().split("\n")
        assert "a" in lines[0]
