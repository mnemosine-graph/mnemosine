from __future__ import annotations

from typing import cast

import asyncpg

from mnemosine.config import settings

_pool: asyncpg.Pool | None = None


async def get_pool() -> asyncpg.Pool:
    """Return the shared asyncpg connection pool, creating it if needed.

    Returns:
        The active asyncpg pool.
    """
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(settings.database_url)
    return _pool


async def close_pool() -> None:
    """Close and discard the shared connection pool."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


async def execute(query: str, *args: object) -> str:
    """Execute a write query (INSERT/UPDATE/DELETE).

    Args:
        query: SQL query with $1, $2, ... placeholders.
        *args: Positional arguments for the query.

    Returns:
        Status string returned by asyncpg (e.g. "UPDATE 1").
    """
    pool = await get_pool()
    return cast(str, await pool.execute(query, *args))


async def fetch_one(query: str, *args: object) -> asyncpg.Record | None:
    """Fetch a single row.

    Args:
        query: SQL query with $1, $2, ... placeholders.
        *args: Positional arguments for the query.

    Returns:
        A single asyncpg.Record, or None if no row matched.
    """
    pool = await get_pool()
    return await pool.fetchrow(query, *args)


async def fetch_all(query: str, *args: object) -> list[asyncpg.Record]:
    """Fetch all matching rows.

    Args:
        query: SQL query with $1, $2, ... placeholders.
        *args: Positional arguments for the query.

    Returns:
        List of asyncpg.Record objects (may be empty).
    """
    pool = await get_pool()
    return cast(list[asyncpg.Record], await pool.fetch(query, *args))
