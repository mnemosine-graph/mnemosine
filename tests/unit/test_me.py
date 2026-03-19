from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from mnemosine.api.main import app


def _make_user(user_id: str = "00000000-0000-0000-0000-000000000001") -> object:
    u = MagicMock()
    u.id = uuid.UUID(user_id)
    u.email = "test@example.com"
    u.display_name = "Test User"
    u.avatar_url = None
    u.is_active = True
    return u


@pytest.mark.asyncio
async def test_get_me_returns_profile_and_limits() -> None:
    """GET /me returns user profile with limits."""
    from mnemosine.api.deps import get_current_user

    user = _make_user()

    async def override_get_current_user() -> object:
        return user

    app.dependency_overrides[get_current_user] = override_get_current_user

    try:
        with patch("mnemosine.api.routers.me.fetch_one", new_callable=AsyncMock) as mock_fetch_one:
            mock_fetch_one.return_value = {
                "tier": "free",
                "max_graphs": 3,
                "max_api_keys": 5,
                "max_ingestion_jobs_per_month": 50,
                "graphs_used": 1,
                "api_keys_used": 2,
                "ingestion_jobs_this_month": 7,
            }
            client = TestClient(app)
            resp = client.get("/me", headers={"Authorization": "Bearer fake-jwt"})
            assert resp.status_code == 200
            data = resp.json()
            assert data["email"] == "test@example.com"
            assert data["limits"]["max_graphs"] == 3
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.mark.asyncio
async def test_get_llm_config_not_found() -> None:
    """GET /me/llm-config returns 404 when no config set."""
    from mnemosine.api.deps import get_current_user
    from mnemosine.api.main import app

    user = _make_user()
    app.dependency_overrides[get_current_user] = lambda: user

    with patch("mnemosine.api.routers.me.fetch_one", AsyncMock(return_value=None)):
        client = TestClient(app)
        resp = client.get("/me/llm-config", headers={"Authorization": "Bearer fake-jwt"})
        assert resp.status_code == 404

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_put_llm_config_stores_config_and_masks_key() -> None:
    """PUT /me/llm-config stores config and returns masked api_keys."""
    from mnemosine.api.deps import get_current_user
    from mnemosine.api.main import app

    user = _make_user()
    app.dependency_overrides[get_current_user] = lambda: user

    config = {
        "extraction": {
            "provider": "openai",
            "base_url": "https://api.openai.com/v1",
            "model": "gpt-4o-mini",
            "api_key": "sk-abcdefgh",
        },
        "embedding": {
            "provider": "openai",
            "base_url": "https://api.openai.com/v1",
            "model": "text-embedding-3-small",
            "api_key": "sk-abcdefgh",
        },
    }
    with patch("mnemosine.api.routers.me.execute", AsyncMock()):
        client = TestClient(app)
        resp = client.put(
            "/me/llm-config",
            json=config,
            headers={"Authorization": "Bearer fake-jwt"},
        )
        assert resp.status_code == 200
        data = resp.json()
        # API keys must be masked in response
        assert data["extraction"]["api_key"] != "sk-abcdefgh"
        assert data["extraction"]["api_key"].startswith("...")
        key = data["extraction"]["api_key"]
        assert key.endswith("fgh") or "****" in key

    app.dependency_overrides.clear()
