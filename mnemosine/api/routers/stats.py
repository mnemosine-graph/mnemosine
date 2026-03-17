from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends

from mnemosine.api.deps import require_permission
from mnemosine.db.stats import get_entity_class_counts, get_job_stats, get_relation_count
from mnemosine.models.stats import GraphStats

logger = structlog.get_logger()

router = APIRouter(prefix="/graphs", tags=["stats"])


@router.get(
    "/{graph_id}/stats",
    response_model=GraphStats,
    dependencies=[Depends(require_permission("read"))],
)
async def graph_stats(graph_id: str) -> GraphStats:
    """Restituisce le statistiche aggregate del graph.

    Args:
        graph_id: UUID del graph da interrogare.

    Returns:
        GraphStats con entity count, relation count, job count e job recenti.
    """
    classes = await get_entity_class_counts(graph_id)
    entity_count = sum(c.count for c in classes)
    relation_count = await get_relation_count(graph_id)
    job_count, recent_jobs = await get_job_stats(graph_id)
    logger.info("stats.fetched", graph_id=graph_id, entity_count=entity_count)
    return GraphStats(
        entity_count=entity_count,
        entity_classes=classes,
        relation_count=relation_count,
        job_count=job_count,
        recent_jobs=recent_jobs,
    )
