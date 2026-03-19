from __future__ import annotations

import structlog

from mnemosine.ingestion.pipeline import celery_app

logger = structlog.get_logger()


@celery_app.task
def delete_user_account(user_id: str) -> None:
    """Account deletion: drop AGE graphs, clean pgvector, delete user row.

    Uses synchronous psycopg2 (not asyncpg) to avoid asyncio.run() inside Celery,
    which is fragile with non-prefork pools. psycopg2-binary is already a project dep.

    Args:
        user_id: UUID string of the user to delete.
    """
    import psycopg2

    from mnemosine.config import settings

    dsn = settings.database_url

    logger.info("user.deletion.started", user_id=user_id)

    conn = psycopg2.connect(dsn)
    graph_ids: list[str] = []
    try:
        with conn.cursor() as cur:
            # 1. Fetch all graph IDs owned by this user
            cur.execute(
                "SELECT id FROM mnemosine_mgmt.graphs WHERE owner_id = %s", (user_id,)
            )
            graph_ids = [str(row[0]) for row in cur.fetchall()]

            # 2. Revoke in-flight Celery ingestion jobs for these graphs
            if graph_ids:
                cur.execute(
                    "SELECT id FROM mnemosine_mgmt.ingestion_jobs "
                    "WHERE graph_id = ANY(%s) AND status IN ('pending', 'running')",
                    (graph_ids,),
                )
                job_ids = [str(row[0]) for row in cur.fetchall()]
                if job_ids:
                    for job_id in job_ids:
                        celery_app.control.revoke(job_id, terminate=True)
                    logger.info("user.deletion.jobs_revoked", count=len(job_ids))

            # 3. Delete pgvector embeddings for each graph
            for graph_id in graph_ids:
                cur.execute(
                    "DELETE FROM mnemosine_mgmt.node_embeddings WHERE graph_id = %s",
                    (graph_id,),
                )

            # 4. Delete user row — cascades to oauth_accounts, user_limits,
            #    user_llm_config, api_keys (CASCADE), graphs owner_id (SET NULL)
            cur.execute("DELETE FROM mnemosine_mgmt.users WHERE id = %s", (user_id,))
            conn.commit()
    finally:
        conn.close()

    # 5. Drop AGE named graphs (requires separate connection per graph
    #    because AGE uses SET search_path which must be per-connection)
    for graph_id in graph_ids:
        try:
            _drop_age_graph_sync(graph_id, dsn)
        except Exception as exc:
            logger.warning("user.deletion.age_drop_failed", graph_id=graph_id, error=str(exc))

    logger.info("user.deletion.completed", user_id=user_id)


def _drop_age_graph_sync(graph_id: str, dsn: str) -> None:
    """Drop a single AGE named graph using a synchronous psycopg2 connection.

    Args:
        graph_id: The graph UUID to drop.
        dsn: PostgreSQL connection string.
    """
    import psycopg2

    conn = psycopg2.connect(dsn)
    try:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("LOAD 'age'")
            cur.execute("SET search_path = ag_catalog, '$user', public")
            cur.execute("SELECT drop_graph(%s, true)", (graph_id,))
    finally:
        conn.close()
