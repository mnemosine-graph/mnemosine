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
