from __future__ import annotations

import asyncio

import asyncpg
import pytest
from httpx import ASGITransport, AsyncClient

TEST_DB_URL = "postgresql://mnemosine_test:mnemosine_test@localhost:5433/mnemosine_test"


@pytest.fixture(scope="session")
def event_loop() -> asyncio.AbstractEventLoop:
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session", autouse=True)
async def setup_db() -> None:
    conn = await asyncpg.connect(TEST_DB_URL)
    with open("mnemosine/db/migrations/001_mgmt_schema.sql") as f:
        sql = f.read()
    await conn.execute(sql)
    await conn.close()


@pytest.fixture
async def client() -> AsyncClient:
    import os

    import mnemosine.db.postgres as db_module

    os.environ["DATABASE_URL"] = TEST_DB_URL
    db_module._pool = None

    from mnemosine.api.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
