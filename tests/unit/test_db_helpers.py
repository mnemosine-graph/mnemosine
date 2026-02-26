from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from mnemosine.db.postgres import execute, fetch_all, fetch_one


@pytest.mark.asyncio
async def test_execute_calls_pool() -> None:
    mock_pool = AsyncMock()
    mock_pool.execute = AsyncMock(return_value="UPDATE 1")
    with patch("mnemosine.db.postgres._pool", mock_pool):
        await execute("UPDATE foo SET bar=$1", 1)
    mock_pool.execute.assert_called_once_with("UPDATE foo SET bar=$1", 1)


@pytest.mark.asyncio
async def test_fetch_one_returns_record() -> None:
    mock_pool = AsyncMock()
    mock_pool.fetchrow = AsyncMock(return_value={"id": 1})
    with patch("mnemosine.db.postgres._pool", mock_pool):
        result = await fetch_one("SELECT * FROM foo WHERE id=$1", 1)
    assert result == {"id": 1}


@pytest.mark.asyncio
async def test_fetch_all_returns_list() -> None:
    mock_pool = AsyncMock()
    mock_pool.fetch = AsyncMock(return_value=[{"id": 1}, {"id": 2}])
    with patch("mnemosine.db.postgres._pool", mock_pool):
        result = await fetch_all("SELECT * FROM foo")
    assert len(result) == 2
