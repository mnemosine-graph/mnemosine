from __future__ import annotations

import pytest

from mnemosine.exceptions import CypherValidationError
from mnemosine.retrieval.cypher import validate_cypher_readonly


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
        validate_cypher_readonly(
            "MATCH (n) WHERE n.desc = 'DELETE this file' RETURN n"
        )

    def test_keyword_inside_double_quoted_string_not_blocked(self) -> None:
        validate_cypher_readonly(
            'MATCH (n) WHERE n.desc = "MERGE these records" RETURN n'
        )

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
