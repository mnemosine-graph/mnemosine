from __future__ import annotations

import json

import structlog

from mnemosine.db.age import age_execute, parse_agtype_value
from mnemosine.db.postgres import fetch_all, fetch_one
from mnemosine.models.stats import EntityClassCount, RecentJob

logger = structlog.get_logger()

RECENT_JOBS_LIMIT = 10


async def get_entity_class_counts(graph_id: str) -> list[EntityClassCount]:
    """Conta le entità per classe da node_embeddings.

    Args:
        graph_id: UUID del graph da interrogare.

    Returns:
        Lista di EntityClassCount ordinata per count DESC.
    """
    rows = await fetch_all(
        """SELECT entity_class, COUNT(*)::int AS cnt
           FROM mnemosine_mgmt.node_embeddings
           WHERE graph_id = $1
           GROUP BY entity_class
           ORDER BY cnt DESC""",
        graph_id,
    )
    return [EntityClassCount(class_name=r["entity_class"], count=r["cnt"]) for r in rows]


async def get_relation_count(graph_id: str) -> int:
    """Conta le relazioni nel grafo AGE. Restituisce 0 se il grafo è vuoto o non ha archi.

    Args:
        graph_id: UUID del graph da interrogare.

    Returns:
        Numero totale di relazioni nel grafo.
    """
    graph_name = f"graph_{graph_id.replace('-', '_')}"
    sql = f"""
        SELECT * FROM cypher('{graph_name}', $$
            MATCH ()-[r]->()
            RETURN COUNT(r) AS n
        $$) AS (n agtype)
    """
    try:
        rows = await age_execute(sql)
    except Exception:
        return 0
    if not rows:
        return 0
    raw = parse_agtype_value(rows[0]["n"])
    # parse_agtype_value may return the raw string (e.g. "42::integer") when the
    # type suffix is not a vertex/edge/path annotation. Strip the suffix and convert.
    if isinstance(raw, str):
        return int(raw.split("::")[0])
    if isinstance(raw, (int, float)):
        return int(raw)
    return 0


def _result_dict(value: str | dict | None) -> dict:
    if not value:
        return {}
    if isinstance(value, dict):
        return value
    result: dict = json.loads(value)
    return result


async def get_job_stats(graph_id: str) -> tuple[int, list[RecentJob]]:
    """Restituisce il conteggio job completati e gli ultimi 10 job.

    Args:
        graph_id: UUID del graph da interrogare.

    Returns:
        Tupla (job_count_completed, ultimi_10_job).
    """
    rows = await fetch_all(
        """SELECT id, file_name, status, created_at, completed_at, result
           FROM mnemosine_mgmt.ingestion_jobs
           WHERE graph_id = $1
           ORDER BY created_at DESC
           LIMIT $2""",
        graph_id,
        RECENT_JOBS_LIMIT,
    )
    completed_row = await fetch_one(
        """SELECT COUNT(*)::int AS n
           FROM mnemosine_mgmt.ingestion_jobs
           WHERE graph_id = $1 AND status = 'completed'""",
        graph_id,
    )
    recent_jobs = [
        RecentJob(
            id=str(r["id"]),
            file_name=r["file_name"],
            status=r["status"],
            created_at=r["created_at"].isoformat(),
            completed_at=r["completed_at"].isoformat() if r["completed_at"] else None,
            entities_created=_result_dict(r["result"]).get("entities_created"),
            relations_created=_result_dict(r["result"]).get("relations_created"),
        )
        for r in rows
    ]
    return (completed_row["n"] if completed_row else 0), recent_jobs
