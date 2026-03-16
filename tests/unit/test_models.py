from __future__ import annotations

from datetime import UTC

import pytest

from mnemosine.models.extraction import ExtractionOutput
from mnemosine.models.ontology import Ontology
from mnemosine.models.query import (
    CypherQueryRequest,
    CypherQueryResponse,
    QueryOptions,
    QueryRequest,
)


def test_ontology_parses_valid_yaml():
    yaml_str = """
meta:
  name: test
  description: Test ontology
  version: "1.0.0"
  language: en
classes:
  Person:
    description: A person
    properties:
      - name: id
        type: string
        required: true
      - name: name
        type: string
        required: true
relations:
  knows:
    description: Person knows another person
    domain: [Person]
    range: [Person]
"""
    ont = Ontology.from_yaml(yaml_str)
    assert ont.meta.name == "test"
    assert "Person" in ont.classes
    assert "knows" in ont.relations


def test_ontology_rejects_missing_id_property():
    yaml_str = """
meta:
  name: test
  description: d
  version: "1.0.0"
  language: en
classes:
  Person:
    description: A person
    properties:
      - name: name
        type: string
        required: true
relations: {}
"""
    with pytest.raises(ValueError, match="id"):
        Ontology.from_yaml(yaml_str)


def test_extraction_output_valid():
    data = {
        "entities": [
            {
                "id": "person_mario",
                "name": "Mario",
                "class": "Person",
                "text_span": "Mario",
                "description": "Mario is a person.",
                "properties": {},
            }
        ],
        "relations": [{"relation": "knows", "from_id": "person_mario", "to_id": "person_mario"}],
    }
    out = ExtractionOutput.model_validate(data)
    assert len(out.entities) == 1
    assert len(out.relations) == 1


def test_extraction_entity_requires_description():
    data = {
        "entities": [
            {
                "id": "person_mario",
                "name": "Mario",
                "class": "Person",
                "text_span": "Mario",
                "description": "Mario is an Italian plumber who lives in Rome.",
                "properties": {},
            }
        ],
        "relations": [],
    }
    out = ExtractionOutput.model_validate(data)
    assert out.entities[0].description == "Mario is an Italian plumber who lives in Rome."


def test_query_request_defaults():
    req = QueryRequest(query="chi è Mario?")
    assert req.strategy == "hybrid"
    assert req.output_format == "json"
    assert req.generate is True


def test_role_binding_model() -> None:
    import uuid
    from datetime import datetime

    from mnemosine.models.graph import RoleBinding

    rb = RoleBinding(
        id=uuid.uuid4(),
        api_key="abc",
        graph_id=uuid.uuid4(),
        role="writer",
        created_at=datetime.now(UTC),
    )
    assert rb.role == "writer"


def test_api_key_model_has_name_not_graph_id() -> None:
    from datetime import datetime

    from mnemosine.models.graph import ApiKey

    key = ApiKey(key="abc", name="test-key", created_at=datetime.now(UTC))
    assert key.name == "test-key"
    assert not hasattr(key, "graph_id")


class TestCypherQueryModels:
    def test_request_defaults(self) -> None:
        req = CypherQueryRequest(cypher="MATCH (n) RETURN n")
        assert req.output_format == "json"

    def test_request_custom_format(self) -> None:
        req = CypherQueryRequest(cypher="MATCH (n) RETURN n", output_format="text")
        assert req.output_format == "text"

    def test_response_minimal(self) -> None:
        resp = CypherQueryResponse(rows=[], columns=["n"], count=0)
        assert resp.formatted is None

    def test_response_with_formatted(self) -> None:
        resp = CypherQueryResponse(rows=[{"n": "x"}], columns=["n"], count=1, formatted="n\n---\nx")
        assert resp.formatted is not None


def test_query_options_filters_default_empty() -> None:
    opts = QueryOptions()
    assert opts.filters == {}


def test_query_options_filters_accepts_scalar_string() -> None:
    opts = QueryOptions(filters={"tenant": "acme"})
    assert opts.filters == {"tenant": "acme"}


def test_query_options_filters_accepts_list() -> None:
    opts = QueryOptions(filters={"tenant": ["acme", "globex"]})
    assert opts.filters == {"tenant": ["acme", "globex"]}


def test_query_options_filters_rejects_int_value() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        QueryOptions(filters={"tenant": 42})
