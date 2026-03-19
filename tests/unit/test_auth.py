from __future__ import annotations

import json
import os
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

# ── validate_master_key ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_valid_master_key_passes() -> None:
    with patch.dict(os.environ, {"MASTER_KEY": "secret"}):
        from mnemosine.config import Settings

        with patch("mnemosine.api.deps.settings", Settings()):
            from mnemosine.api.deps import validate_master_key

            await validate_master_key("secret")  # must not raise


@pytest.mark.asyncio
async def test_invalid_master_key_raises_401() -> None:
    with patch.dict(os.environ, {"MASTER_KEY": "secret"}):
        from mnemosine.config import Settings

        with patch("mnemosine.api.deps.settings", Settings()):
            from mnemosine.api.deps import validate_master_key

            with pytest.raises(HTTPException) as exc_info:
                await validate_master_key("wrong")
    assert exc_info.value.status_code == 401


# ── check_permission ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_permission_granted_for_writer_role() -> None:
    from mnemosine.api.deps import check_permission

    with patch(
        "mnemosine.api.deps.fetch_all", new_callable=AsyncMock, return_value=[{"role": "writer"}]
    ):
        await check_permission("api-key", "graph-uuid", "write")  # must not raise


@pytest.mark.asyncio
async def test_permission_denied_when_no_bindings() -> None:
    from mnemosine.api.deps import check_permission

    with (
        patch("mnemosine.api.deps.fetch_all", new_callable=AsyncMock, return_value=[]),
        pytest.raises(HTTPException) as exc_info,
    ):
        await check_permission("api-key", "graph-uuid", "read")
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_permission_denied_when_role_insufficient() -> None:
    from mnemosine.api.deps import check_permission

    # reader does not have 'write'
    with (
        patch(
            "mnemosine.api.deps.fetch_all",
            new_callable=AsyncMock,
            return_value=[{"role": "reader"}],
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        await check_permission("api-key", "graph-uuid", "write")
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_admin_role_has_all_permissions() -> None:
    from mnemosine.api.deps import check_permission

    with patch(
        "mnemosine.api.deps.fetch_all", new_callable=AsyncMock, return_value=[{"role": "admin"}]
    ):
        await check_permission("api-key", "graph-uuid", "admin")  # must not raise


# ── require_permission ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_require_permission_delegates_to_check_permission() -> None:
    from unittest.mock import AsyncMock, MagicMock, patch

    from mnemosine.api.deps import require_permission

    mock_request = MagicMock()
    mock_request.path_params = {"graph_id": "graph-uuid"}

    dep = require_permission("write")
    with patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock) as mock_check:
        await dep(request=mock_request, x_master_key=None, x_api_key="some-key")
    mock_check.assert_awaited_once_with("some-key", "graph-uuid", "write")


@pytest.mark.asyncio
async def test_require_permission_bypasses_with_valid_master_key() -> None:
    from unittest.mock import MagicMock, patch

    from mnemosine.api.deps import require_permission

    request = MagicMock()
    request.path_params = {"graph_id": "graph-uuid"}
    dep = require_permission("read")
    with patch("mnemosine.api.deps.settings") as mock_settings:
        mock_settings.master_key = "master-secret"
        # master key fornita → nessun check sul DB
        await dep(request, x_master_key="master-secret", x_api_key=None)  # must not raise


@pytest.mark.asyncio
async def test_require_permission_rejects_invalid_master_key() -> None:
    from unittest.mock import MagicMock, patch

    from fastapi import HTTPException

    from mnemosine.api.deps import require_permission

    request = MagicMock()
    request.path_params = {"graph_id": "graph-uuid"}
    dep = require_permission("read")
    with patch("mnemosine.api.deps.settings") as mock_settings:
        mock_settings.master_key = "master-secret"
        with pytest.raises(HTTPException) as exc_info:
            await dep(request, x_master_key="wrong-key", x_api_key=None)
        assert exc_info.value.status_code == 401


# ── OTP token exchange ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_token_exchange_invalid_otp() -> None:
    """POST /auth/token with unknown OTP returns 401."""
    from mnemosine.api.main import app

    with patch("mnemosine.api.routers.auth.get_redis") as mock_redis_ctx:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(return_value=None)
        mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)
        client = TestClient(app)
        resp = client.post("/auth/token", json={"otp": "nonexistent-otp"})
        assert resp.status_code == 401


@pytest.mark.asyncio
async def test_token_exchange_valid_otp() -> None:
    """POST /auth/token with valid OTP returns access_token and deletes OTP."""
    from mnemosine.api.main import app

    mock_client = AsyncMock()
    mock_client.get = AsyncMock(
        return_value=json.dumps({"jwt": "test.jwt.token"}).encode()
    )
    mock_client.delete = AsyncMock()

    with patch("mnemosine.api.routers.auth.get_redis") as mock_redis_ctx:
        mock_redis_ctx.return_value.__aenter__ = AsyncMock(return_value=mock_client)
        mock_redis_ctx.return_value.__aexit__ = AsyncMock(return_value=False)
        client = TestClient(app)
        resp = client.post("/auth/token", json={"otp": "valid-otp"})
        assert resp.status_code == 200
        assert resp.json()["access_token"] == "test.jwt.token"
        mock_client.delete.assert_called_once()
