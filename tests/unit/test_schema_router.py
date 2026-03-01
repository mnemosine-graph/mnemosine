from __future__ import annotations

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from mnemosine.api.main import app

client = TestClient(app)

GRAPH_ID = "00000000-0000-0000-0000-000000000001"
HEADERS = {"x-api-key": "test-key"}


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.schema.get_graph_schema", new_callable=AsyncMock)
def test_schema_returns_classes_and_relations(
    mock_schema: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_schema.return_value = {
        "entity_classes": ["Person", "Organization"],
        "relation_types": ["WORKS_AT"],
        "properties": {
            "Person": ["name", "birth_year"],
            "Organization": ["name"],
        },
    }
    resp = client.get(f"/graphs/{GRAPH_ID}/schema", headers=HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["entity_classes"] == ["Person", "Organization"]
    assert data["relation_types"] == ["WORKS_AT"]
    assert "Person" in data["properties"]


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.schema.get_graph_schema", new_callable=AsyncMock)
def test_schema_empty_graph(
    mock_schema: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_schema.return_value = {
        "entity_classes": [],
        "relation_types": [],
        "properties": {},
    }
    resp = client.get(f"/graphs/{GRAPH_ID}/schema", headers=HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["entity_classes"] == []
