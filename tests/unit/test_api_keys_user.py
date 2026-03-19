from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from mnemosine.api.main import app


def _make_user(user_id: str = "00000000-0000-0000-0000-000000000001") -> object:
    """Create a mock user for testing."""
    import types
    u = types.SimpleNamespace()
    u.id = uuid.UUID(user_id)
    u.email = "test@example.com"
    u.is_active = True
    return u


@pytest.mark.asyncio
async def test_list_api_keys_with_jwt_returns_only_owned() -> None:
    """GET /api-keys with JWT returns only keys owned by the user."""
    from mnemosine.api.deps import get_current_user_optional

    user = _make_user()
    app.dependency_overrides[get_current_user_optional] = lambda: user

    with patch("mnemosine.api.routers.api_keys.fetch_all", AsyncMock(return_value=[
        {"key": "k1", "name": "my-key", "created_at": "2026-01-01"},
    ])) as mock_fetch:
        client = TestClient(app)
        resp = client.get("/api-keys", headers={"Authorization": "Bearer fake-jwt"})
        assert resp.status_code == 200
        assert len(resp.json()) == 1
        call_args = mock_fetch.call_args[0]
        assert "owner_id" in call_args[0]

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_api_key_at_limit_returns_429() -> None:
    """POST /api-keys returns 429 when max_api_keys limit is reached."""
    from mnemosine.api.deps import get_current_user_optional

    user = _make_user()
    app.dependency_overrides[get_current_user_optional] = lambda: user

    with (
        patch("mnemosine.api.routers.api_keys.fetch_one", AsyncMock(return_value={
            "max_graphs": 3, "max_api_keys": 5, "max_ingestion_jobs_per_month": 50,
        })),
        patch("mnemosine.api.routers.api_keys.fetch_all", AsyncMock(return_value=[
            {"key": f"k{i}"} for i in range(5)  # at limit
        ])),
    ):
        client = TestClient(app)
        resp = client.post(
            "/api-keys",
            json={"name": "new-key"},
            headers={"Authorization": "Bearer fake-jwt"},
        )
        assert resp.status_code == 429
        assert resp.json()["detail"]["limit"] == "max_api_keys"

    app.dependency_overrides.clear()
