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
    in the migrations/ directory sequentially, skipping files that have
    already been applied.
    """
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable is not set")

    conn = await asyncpg.connect(database_url)
    try:
        # Bootstrap: ensure the schema and tracking table exist before any
        # migration runs. Both statements are idempotent.
        await conn.execute("CREATE SCHEMA IF NOT EXISTS mnemosine_mgmt")
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS mnemosine_mgmt.migrations (
                filename   TEXT        PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )

        applied: set[str] = {
            r["filename"]
            for r in await conn.fetch("SELECT filename FROM mnemosine_mgmt.migrations")
        }

        migration_files = sorted(
            f for f in os.listdir(MIGRATIONS_DIR) if f.endswith(".sql")
        )

        applied_count = 0
        for filename in migration_files:
            if filename in applied:
                logger.info("migration.skipped", filename=filename)
                continue
            path = os.path.join(MIGRATIONS_DIR, filename)
            with open(path) as f:
                sql = f.read()
            await conn.execute(sql)
            await conn.execute(
                "INSERT INTO mnemosine_mgmt.migrations (filename) VALUES ($1)",
                filename,
            )
            logger.info("migration.applied", filename=filename)
            applied_count += 1
    finally:
        await conn.close()

    logger.info("migrations.complete", count=applied_count)


if __name__ == "__main__":
    asyncio.run(run_migrations())
