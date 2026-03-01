# tests/unit/test_role_bindings_router.py
from __future__ import annotations

import os
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient


def _client() -> TestClient:
    with patch.dict(os.environ, {"MASTER_KEY": "secret"}):
        from mnemosine.api.main import app
    return TestClient(app)


def test_list_bindings_requires_master_key() -> None:
    response = _client().get("/role-bindings")
    assert response.status_code == 422


def test_create_binding_succeeds() -> None:
    with (
        patch(
            "mnemosine.api.routers.role_bindings.execute",
            new_callable=AsyncMock,
            return_value="INSERT 1",
        ),
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        response = _client().post(
            "/role-bindings",
            json={
                "api_key": "key1",
                "graph_id": "00000000-0000-0000-0000-000000000001",
                "role": "writer",
            },
            headers={"X-Master-Key": "secret"},
        )
    assert response.status_code == 201
    data = response.json()
    assert data["role"] == "writer"


def test_create_binding_invalid_role_returns_422() -> None:
    with patch.dict(os.environ, {"MASTER_KEY": "secret"}):
        response = _client().post(
            "/role-bindings",
            json={"api_key": "key1", "graph_id": "uuid", "role": "superuser"},
            headers={"X-Master-Key": "secret"},
        )
    assert response.status_code == 422


def test_list_bindings_filtered_by_api_key() -> None:
    with (
        patch(
            "mnemosine.api.routers.role_bindings.fetch_all", new_callable=AsyncMock, return_value=[]
        ) as mock_fetch,
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        _client().get("/role-bindings?api_key=key1", headers={"X-Master-Key": "secret"})
    call_args = mock_fetch.call_args
    assert "key1" in call_args.args
