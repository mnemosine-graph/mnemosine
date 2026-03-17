from __future__ import annotations

from pydantic import BaseModel


class EntityClassCount(BaseModel):
    """Entity count for a single ontology class."""

    class_name: str
    count: int


class RecentJob(BaseModel):
    """Summary of a single ingestion job for the dashboard."""

    id: str
    file_name: str | None
    status: str
    created_at: str
    completed_at: str | None
    entities_created: int | None
    relations_created: int | None


class GraphStats(BaseModel):
    """Aggregate statistics for a knowledge graph.

    entity_classes is ordered by count DESC.
    recent_jobs contains the latest 10 jobs regardless of status.
    job_count counts only completed jobs.
    """

    entity_count: int
    entity_classes: list[EntityClassCount]
    relation_count: int
    job_count: int
    recent_jobs: list[RecentJob]
