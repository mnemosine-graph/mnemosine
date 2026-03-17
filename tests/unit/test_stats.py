from __future__ import annotations

from mnemosine.models.stats import EntityClassCount, GraphStats, RecentJob


def test_entity_class_count_model() -> None:
    m = EntityClassCount(class_name="Person", count=42)
    assert m.class_name == "Person"
    assert m.count == 42


def test_recent_job_model_with_nulls() -> None:
    m = RecentJob(
        id="job-1",
        file_name=None,
        status="pending",
        created_at="2026-03-17T10:00:00",
        completed_at=None,
        entities_created=None,
        relations_created=None,
    )
    assert m.status == "pending"
    assert m.completed_at is None


def test_graph_stats_model() -> None:
    stats = GraphStats(
        entity_count=10,
        entity_classes=[EntityClassCount(class_name="Person", count=10)],
        relation_count=5,
        job_count=3,
        recent_jobs=[],
    )
    assert stats.entity_count == 10
    assert len(stats.entity_classes) == 1
