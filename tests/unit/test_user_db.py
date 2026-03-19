from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from mnemosine.db.user_db import get_user_manager


@pytest.mark.asyncio
async def test_get_user_manager_returns_manager() -> None:
    """get_user_manager dependency yields a UserManager instance."""
    from mnemosine.db.user_db import UserManager

    mock_db = AsyncMock()

    manager_gen = get_user_manager(mock_db)
    manager = await manager_gen.__anext__()
    assert isinstance(manager, UserManager)
