from __future__ import annotations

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
