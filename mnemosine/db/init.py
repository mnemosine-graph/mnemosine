from __future__ import annotations

import asyncio
import os

import asyncpg
import structlog

logger = structlog.get_logger()

MIGRATIONS_DIR = os.path.join(os.path.dirname(__file__), "migrations")


async def run_migrations() -> None:
    """Apply all SQL migration files to the database in filename order.

    Reads the DATABASE_URL from the environment and applies each .sql file
    in the migrations/ directory sequentially.
    """
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable is not set")

    conn = await asyncpg.connect(database_url)
    try:
        migration_files = sorted(
            f for f in os.listdir(MIGRATIONS_DIR) if f.endswith(".sql")
        )
        for filename in migration_files:
            path = os.path.join(MIGRATIONS_DIR, filename)
            with open(path) as f:
                sql = f.read()
            await conn.execute(sql)
            logger.info("migration.applied", filename=filename)
    finally:
        await conn.close()

    logger.info("migrations.complete", count=len(migration_files))


if __name__ == "__main__":
    asyncio.run(run_migrations())
