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
    response = client.post(
        "/graphs/test-uuid/ingest",
        files={"file": ("test.txt", b"hello", "text/plain")},
    )
    assert response.status_code in (401, 422)


def test_query_formats_returns_list() -> None:
    with (
        patch(
            "mnemosine.api.deps.fetch_all",
            new_callable=AsyncMock,
            return_value=[{"role": "reader"}],
        ),
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        from mnemosine.api.main import app

        client = TestClient(app)
        response = client.get(
            "/graphs/test-uuid/query/formats",
            headers={"X-Api-Key": "test-key"},
        )
    assert response.status_code == 200
    assert "json" in response.json()["formats"]


def test_list_api_keys_requires_master_key() -> None:
    with patch.dict(os.environ, {"MASTER_KEY": "secret"}):
        from mnemosine.api.main import app

        client = TestClient(app)
        response = client.get("/api-keys")
    assert response.status_code == 401  # no auth provided


def test_list_api_keys_wrong_master_key_returns_401() -> None:
    with patch.dict(os.environ, {"MASTER_KEY": "secret"}):
        from mnemosine.api.main import app

        client = TestClient(app)
        response = client.get("/api-keys", headers={"X-Master-Key": "wrong"})
    assert response.status_code == 401


def test_create_api_key_with_master_key() -> None:
    with (
        patch(
            "mnemosine.api.routers.api_keys.execute",
            new_callable=AsyncMock,
            return_value="INSERT 1",
        ),
        patch("mnemosine.config.settings.master_key", "secret"),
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


def test_create_graph_requires_master_key() -> None:
    with patch.dict(os.environ, {"MASTER_KEY": "secret"}):
        from mnemosine.api.main import app

        client = TestClient(app)
        response = client.post("/graphs", json={"name": "test", "llm_config": {}})
    assert response.status_code in (401, 422)


def test_get_graphs_with_master_key_returns_all() -> None:
    with (
        patch("mnemosine.api.routers.graphs.fetch_all", new_callable=AsyncMock, return_value=[]),
        patch("mnemosine.config.settings.master_key", "secret"),
    ):
        from mnemosine.api.main import app

        client = TestClient(app)
        response = client.get("/graphs", headers={"X-Master-Key": "secret"})
    assert response.status_code == 200
    assert response.json() == []


def test_get_graphs_without_any_key_returns_401() -> None:
    with patch.dict(os.environ, {"MASTER_KEY": "secret"}):
        from mnemosine.api.main import app

        client = TestClient(app)
        response = client.get("/graphs")
    assert response.status_code == 401


def test_cypher_query_rejects_write_query() -> None:
    with (
        patch(
            "mnemosine.api.deps.fetch_all",
            new_callable=AsyncMock,
            return_value=[{"role": "reader"}],
        ),
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        from mnemosine.api.main import app

        client = TestClient(app)
        response = client.post(
            "/graphs/test-uuid/query/cypher",
            json={"cypher": "CREATE (n:Person {name: 'X'}) RETURN n"},
            headers={"X-Api-Key": "test-key"},
        )
    assert response.status_code == 422
    assert "CREATE" in response.json()["detail"]


def test_cypher_query_requires_api_key() -> None:
    from mnemosine.api.main import app

    client = TestClient(app)
    response = client.post(
        "/graphs/test-uuid/query/cypher",
        json={"cypher": "MATCH (n) RETURN n"},
    )
    assert response.status_code in (401, 422)


def test_cypher_query_returns_rows_on_valid_query() -> None:
    mock_result = {
        "rows": [{"n": {"id": "p1", "name": "Mario"}}],
        "columns": ["n"],
        "count": 1,
    }
    with (
        patch(
            "mnemosine.api.deps.fetch_all",
            new_callable=AsyncMock,
            return_value=[{"role": "reader"}],
        ),
        patch(
            "mnemosine.api.routers.query.execute_readonly_cypher",
            new_callable=AsyncMock,
            return_value=mock_result,
        ),
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        from mnemosine.api.main import app

        client = TestClient(app)
        response = client.post(
            "/graphs/test-uuid/query/cypher",
            json={"cypher": "MATCH (n) RETURN n"},
            headers={"X-Api-Key": "test-key"},
        )
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 1
    assert data["columns"] == ["n"]


def test_cypher_query_rejects_unsupported_format() -> None:
    with (
        patch(
            "mnemosine.api.deps.fetch_all",
            new_callable=AsyncMock,
            return_value=[{"role": "reader"}],
        ),
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        from mnemosine.api.main import app

        client = TestClient(app)
        response = client.post(
            "/graphs/test-uuid/query/cypher",
            json={"cypher": "MATCH (n) RETURN n", "output_format": "dot"},
            headers={"X-Api-Key": "test-key"},
        )
    assert response.status_code == 422
    assert "Unsupported" in response.json()["detail"]
