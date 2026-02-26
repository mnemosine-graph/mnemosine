from __future__ import annotations

import pytest

from mnemosine.models.extraction import ExtractionOutput
from mnemosine.models.ontology import Ontology
from mnemosine.models.query import QueryRequest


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
            {"id": "person_mario", "name": "Mario", "class": "Person",
             "text_span": "Mario", "properties": {}}
        ],
        "relations": [
            {"relation": "knows", "from_id": "person_mario", "to_id": "person_mario"}
        ]
    }
    out = ExtractionOutput.model_validate(data)
    assert len(out.entities) == 1
    assert len(out.relations) == 1


def test_query_request_defaults():
    req = QueryRequest(query="chi è Mario?")
    assert req.strategy == "hybrid"
    assert req.output_format == "json"
    assert req.generate is True


def test_role_binding_model() -> None:
    from mnemosine.models.graph import RoleBinding
    import uuid
    from datetime import datetime, timezone

    rb = RoleBinding(
        id=uuid.uuid4(),
        api_key="abc",
        graph_id=uuid.uuid4(),
        role="writer",
        created_at=datetime.now(timezone.utc),
    )
    assert rb.role == "writer"


def test_api_key_model_has_name_not_graph_id() -> None:
    from mnemosine.models.graph import ApiKey
    from datetime import datetime, timezone

    key = ApiKey(key="abc", name="test-key", created_at=datetime.now(timezone.utc))
    assert key.name == "test-key"
    assert not hasattr(key, "graph_id")
