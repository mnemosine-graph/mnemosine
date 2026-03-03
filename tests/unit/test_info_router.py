from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from mnemosine.api.deps import resolve_role
from mnemosine.api.main import app

client = TestClient(app)

GRAPH_ID = "00000000-0000-0000-0000-000000000001"
HEADERS = {"x-api-key": "test-key"}
MASTER_HEADERS = {"x-master-key": "test-master-key"}


def _override_role(role: str) -> Any:
    """Return an async function that overrides resolve_role to return a fixed role."""

    async def _override() -> str:
        return role

    return _override


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.info.get_graph_schema", new_callable=AsyncMock)
def test_info_returns_schema_and_role(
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
    app.dependency_overrides[resolve_role] = _override_role("reader")
    try:
        resp = client.get(f"/graphs/{GRAPH_ID}/info", headers=HEADERS)
        assert resp.status_code == 200
        data = resp.json()
        assert data["entity_classes"] == ["Person", "Organization"]
        assert data["relation_types"] == ["WORKS_AT"]
        assert "Person" in data["properties"]
        assert data["role"] == "reader"
    finally:
        app.dependency_overrides.pop(resolve_role, None)


@patch("mnemosine.api.deps.settings")  # needed for require_permission master key check
@patch("mnemosine.api.routers.info.get_graph_schema", new_callable=AsyncMock)
def test_info_master_key_returns_master_role(
    mock_schema: AsyncMock,
    mock_settings: AsyncMock,
) -> None:
    mock_settings.master_key = "test-master-key"
    mock_schema.return_value = {
        "entity_classes": [],
        "relation_types": [],
        "properties": {},
    }
    app.dependency_overrides[resolve_role] = _override_role("master")
    try:
        resp = client.get(f"/graphs/{GRAPH_ID}/info", headers=MASTER_HEADERS)
        assert resp.status_code == 200
        data = resp.json()
        assert data["role"] == "master"
        assert data["entity_classes"] == []
    finally:
        app.dependency_overrides.pop(resolve_role, None)


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.info.get_graph_schema", new_callable=AsyncMock)
def test_info_returns_writer_role(
    mock_schema: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_schema.return_value = {
        "entity_classes": ["Person"],
        "relation_types": [],
        "properties": {"Person": ["name"]},
    }
    app.dependency_overrides[resolve_role] = _override_role("writer")
    try:
        resp = client.get(f"/graphs/{GRAPH_ID}/info", headers=HEADERS)
        assert resp.status_code == 200
        data = resp.json()
        assert data["role"] == "writer"
    finally:
        app.dependency_overrides.pop(resolve_role, None)


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.info.get_graph_schema", new_callable=AsyncMock)
def test_info_returns_admin_role(
    mock_schema: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_schema.return_value = {
        "entity_classes": ["Person"],
        "relation_types": [],
        "properties": {"Person": ["name"]},
    }
    app.dependency_overrides[resolve_role] = _override_role("admin")
    try:
        resp = client.get(f"/graphs/{GRAPH_ID}/info", headers=HEADERS)
        assert resp.status_code == 200
        data = resp.json()
        assert data["role"] == "admin"
    finally:
        app.dependency_overrides.pop(resolve_role, None)


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.info.get_graph_schema", new_callable=AsyncMock)
def test_info_empty_graph(
    mock_schema: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_schema.return_value = {
        "entity_classes": [],
        "relation_types": [],
        "properties": {},
    }
    app.dependency_overrides[resolve_role] = _override_role("reader")
    try:
        resp = client.get(f"/graphs/{GRAPH_ID}/info", headers=HEADERS)
        assert resp.status_code == 200
        data = resp.json()
        assert data["entity_classes"] == []
        assert data["role"] == "reader"
    finally:
        app.dependency_overrides.pop(resolve_role, None)
