from __future__ import annotations

import json
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from mnemosine.api.main import app

_LLM_CONFIG = {
    "extraction": {
        "provider": "openai",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_key": "sk-x",
    },
    "embedding": {
        "provider": "openai",
        "base_url": "https://api.openai.com/v1",
        "model": "text-embedding-3-small",
        "api_key": "sk-x",
    },
}

_LLM_CONFIG_DEFAULT = {
    "extraction": {
        "provider": "openai",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "api_key": "sk-default",
    },
    "embedding": {
        "provider": "openai",
        "base_url": "https://api.openai.com/v1",
        "model": "text-embedding-3-small",
        "api_key": "sk-default",
    },
}


def _make_user(user_id: str = "00000000-0000-0000-0000-000000000001") -> object:
    """Create a mock user object for testing."""
    import types

    u = types.SimpleNamespace()
    u.id = uuid.UUID(user_id)
    u.email = "test@example.com"
    u.is_active = True
    return u


@pytest.mark.asyncio
async def test_list_graphs_with_jwt_scoped_to_owner() -> None:
    """GET /graphs with JWT returns only graphs owned by the authenticated user."""
    from mnemosine.api.deps import get_current_user_optional

    user = _make_user()
    user_id = str(user.id)
    app.dependency_overrides[get_current_user_optional] = lambda: user

    with patch(
        "mnemosine.api.routers.graphs.fetch_all",
        AsyncMock(return_value=[{"id": "graph-1", "name": "My Graph", "created_at": "2026-01-01"}]),
    ) as mock_fetch:
        client = TestClient(app)
        resp = client.get("/graphs", headers={"Authorization": "Bearer fake-jwt"})
        assert resp.status_code == 200
        # Verify the query filtered by owner_id
        call_args = mock_fetch.call_args[0]
        assert "owner_id" in call_args[0]
        assert call_args[1] == user_id

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_graph_with_jwt_at_limit_returns_429() -> None:
    """POST /graphs with JWT returns 429 when max_graphs limit is reached."""
    from mnemosine.api.deps import get_current_user_optional

    user = _make_user()
    app.dependency_overrides[get_current_user_optional] = lambda: user

    with (
        patch(
            "mnemosine.api.routers.graphs.fetch_one",
            AsyncMock(return_value={
                "max_graphs": 3,
                "max_api_keys": 5,
                "max_ingestion_jobs_per_month": 50,
            }),
        ),
        patch(
            "mnemosine.api.routers.graphs.fetch_all",
            AsyncMock(return_value=[{"id": f"g{i}"} for i in range(3)]),
        ),
    ):
        client = TestClient(app)
        resp = client.post(
            "/graphs",
            json={"name": "new-graph", "llm_config": _LLM_CONFIG},
            headers={"Authorization": "Bearer fake-jwt"},
        )
        assert resp.status_code == 429
        assert resp.json()["detail"]["limit"] == "max_graphs"

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_graph_with_jwt_inherits_llm_config() -> None:
    """POST /graphs with JWT and no llm_config inherits user's default LLM config."""
    from mnemosine.api.deps import get_current_user_optional

    user = _make_user()
    app.dependency_overrides[get_current_user_optional] = lambda: user

    execute_mock = AsyncMock()
    with (
        patch(
            "mnemosine.api.routers.graphs.fetch_one",
            AsyncMock(return_value={
                "max_graphs": 3,
                "max_api_keys": 5,
                "max_ingestion_jobs_per_month": 50,
            }),
        ),
        patch(
            "mnemosine.api.routers.graphs.fetch_all",
            AsyncMock(side_effect=[
                [],  # graphs_used = 0
                [{"llm_config": json.dumps(_LLM_CONFIG_DEFAULT)}],  # user llm_config
            ]),
        ),
        patch("mnemosine.api.routers.graphs.execute", execute_mock),
        patch("mnemosine.api.routers.graphs.create_graph", AsyncMock()),
    ):
        client = TestClient(app)
        resp = client.post(
            "/graphs",
            json={"name": "new-graph"},  # no llm_config
            headers={"Authorization": "Bearer fake-jwt"},
        )
        assert resp.status_code == 201
        # Verify stored config is the user's default
        insert_call = execute_mock.call_args_list[0]
        stored_config = json.loads(insert_call[0][3])
        assert stored_config["extraction"]["api_key"] == "sk-default"

    app.dependency_overrides.clear()
