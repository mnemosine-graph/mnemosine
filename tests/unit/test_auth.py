from __future__ import annotations

import os
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException


# ── validate_master_key ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_valid_master_key_passes() -> None:
    os.environ["MASTER_KEY"] = "secret"
    from mnemosine.config import Settings
    with patch("mnemosine.api.deps.settings", Settings()):
        from mnemosine.api.deps import validate_master_key
        await validate_master_key("secret")  # must not raise


@pytest.mark.asyncio
async def test_invalid_master_key_raises_401() -> None:
    os.environ["MASTER_KEY"] = "secret"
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

    with patch("mnemosine.api.deps.fetch_all", new_callable=AsyncMock,
               return_value=[{"role": "writer"}]):
        await check_permission("api-key", "graph-uuid", "write")  # must not raise


@pytest.mark.asyncio
async def test_permission_denied_when_no_bindings() -> None:
    from mnemosine.api.deps import check_permission

    with patch("mnemosine.api.deps.fetch_all", new_callable=AsyncMock,
               return_value=[]):
        with pytest.raises(HTTPException) as exc_info:
            await check_permission("api-key", "graph-uuid", "read")
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_permission_denied_when_role_insufficient() -> None:
    from mnemosine.api.deps import check_permission

    # reader does not have 'write'
    with patch("mnemosine.api.deps.fetch_all", new_callable=AsyncMock,
               return_value=[{"role": "reader"}]):
        with pytest.raises(HTTPException) as exc_info:
            await check_permission("api-key", "graph-uuid", "write")
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_admin_role_has_all_permissions() -> None:
    from mnemosine.api.deps import check_permission

    with patch("mnemosine.api.deps.fetch_all", new_callable=AsyncMock,
               return_value=[{"role": "admin"}]):
        await check_permission("api-key", "graph-uuid", "admin")  # must not raise
