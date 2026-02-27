from __future__ import annotations

import asyncio
import contextlib
from typing import cast

import asyncpg

from mnemosine.config import settings
from mnemosine.exceptions import DatabaseConnectionError

_pool: asyncpg.Pool | None = None

_RETRYABLE_ERRORS = (
    asyncpg.exceptions.CannotConnectNowError,
    asyncpg.exceptions.TooManyConnectionsError,
    asyncpg.exceptions.ConnectionDoesNotExistError,
    asyncpg.exceptions.ConnectionFailureError,
    OSError,
)

_MAX_POOL_RETRIES = 5
_POOL_RETRY_DELAY = 2.0


async def get_pool() -> asyncpg.Pool:
    """Return the shared asyncpg connection pool, creating it if needed.

    Retries pool creation on transient connection failures (e.g. database
    not yet fully ready after a restart).

    Returns:
        The active asyncpg pool.
    """
    global _pool
    if _pool is None:
        last_exc: Exception | None = None
        for attempt in range(_MAX_POOL_RETRIES):
            try:
                _pool = await asyncpg.create_pool(settings.database_url)
                break
            except _RETRYABLE_ERRORS as exc:
                last_exc = exc
                if attempt < _MAX_POOL_RETRIES - 1:
                    await asyncio.sleep(_POOL_RETRY_DELAY)
        else:
            raise DatabaseConnectionError(
                f"Could not connect to database after {_MAX_POOL_RETRIES} attempts"
            ) from last_exc
    assert _pool is not None  # the for/else above guarantees this
    return _pool


async def reset_pool() -> None:
    """Close and reset the shared pool so it will be recreated on next use.

    Called when a query detects the pool is in a broken state.
    """
    global _pool
    if _pool is not None:
        with contextlib.suppress(Exception):
            await _pool.close()
        _pool = None


async def close_pool() -> None:
    """Close and discard the shared connection pool."""
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


async def execute(query: str, *args: object) -> str:
    """Execute a write query (INSERT/UPDATE/DELETE).

    Resets and recreates the pool on transient connection errors and retries once.

    Args:
        query: SQL query with $1, $2, ... placeholders.
        *args: Positional arguments for the query.

    Returns:
        Status string returned by asyncpg (e.g. "UPDATE 1").
    """
    for attempt in range(2):
        pool = await get_pool()
        try:
            return cast(str, await pool.execute(query, *args))
        except _RETRYABLE_ERRORS:
            if attempt == 0:
                await reset_pool()
            else:
                raise
    raise AssertionError("unreachable")  # pragma: no cover


async def fetch_one(query: str, *args: object) -> asyncpg.Record | None:
    """Fetch a single row.

    Resets and recreates the pool on transient connection errors and retries once.

    Args:
        query: SQL query with $1, $2, ... placeholders.
        *args: Positional arguments for the query.

    Returns:
        A single asyncpg.Record, or None if no row matched.
    """
    for attempt in range(2):
        pool = await get_pool()
        try:
            return await pool.fetchrow(query, *args)
        except _RETRYABLE_ERRORS:
            if attempt == 0:
                await reset_pool()
            else:
                raise
    raise AssertionError("unreachable")  # pragma: no cover


async def fetch_all(query: str, *args: object) -> list[asyncpg.Record]:
    """Fetch all matching rows.

    Resets and recreates the pool on transient connection errors and retries once.

    Args:
        query: SQL query with $1, $2, ... placeholders.
        *args: Positional arguments for the query.

    Returns:
        List of asyncpg.Record objects (may be empty).
    """
    for attempt in range(2):
        pool = await get_pool()
        try:
            return cast(list[asyncpg.Record], await pool.fetch(query, *args))
        except _RETRYABLE_ERRORS:
            if attempt == 0:
                await reset_pool()
            else:
                raise
    raise AssertionError("unreachable")  # pragma: no cover
