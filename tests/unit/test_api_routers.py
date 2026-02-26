from __future__ import annotations

import os
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient


def test_health_returns_200() -> None:
    from mnemosine.api.main import app
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ingest_without_api_key_returns_422_or_401() -> None:
    from mnemosine.api.main import app
    client = TestClient(app)
    response = client.post("/graphs/test-uuid/ingest", json={"text": "hello"})
    assert response.status_code in (401, 422)


def test_query_formats_returns_list() -> None:
    from mnemosine.api.main import app
    client = TestClient(app)
    with patch("mnemosine.api.deps.fetch_one", new_callable=AsyncMock,
               return_value={"graph_id": "test-uuid"}):
        response = client.get(
            "/graphs/test-uuid/query/formats",
            headers={"X-API-Key": "test-key"},
        )
    assert response.status_code == 200
    data = response.json()
    assert "formats" in data
    assert "json" in data["formats"]


def test_list_api_keys_requires_master_key() -> None:
    with patch.dict(os.environ, {"MASTER_KEY": "secret"}):
        from mnemosine.api.main import app
        client = TestClient(app)
        response = client.get("/api-keys")
    assert response.status_code == 422  # header mancante


def test_list_api_keys_wrong_master_key_returns_401() -> None:
    with patch.dict(os.environ, {"MASTER_KEY": "secret"}):
        from mnemosine.api.main import app
        client = TestClient(app)
        response = client.get("/api-keys", headers={"X-Master-Key": "wrong"})
    assert response.status_code == 401


def test_create_api_key_with_master_key() -> None:
    with (
        patch("mnemosine.api.routers.api_keys.execute",
              new_callable=AsyncMock, return_value="INSERT 1"),
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        from mnemosine.api.main import app
        client = TestClient(app)
        response = client.post(
            "/api-keys",
            json={"name": "my-key"},
            headers={"X-Master-Key": "secret"},
        )
    assert response.status_code == 201
    assert "key" in response.json()
