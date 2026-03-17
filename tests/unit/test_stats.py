from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from mnemosine.db.stats import get_entity_class_counts, get_job_stats, get_relation_count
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


@pytest.mark.asyncio
async def test_get_entity_class_counts_returns_sorted_list() -> None:
    mock_rows = [
        {"entity_class": "Person", "cnt": 61},
        {"entity_class": "Company", "cnt": 38},
    ]
    with patch("mnemosine.db.stats.fetch_all", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = mock_rows
        result = await get_entity_class_counts("some-graph-id")
    assert len(result) == 2
    assert result[0].class_name == "Person"
    assert result[0].count == 61
    assert result[1].class_name == "Company"
    assert result[1].count == 38


@pytest.mark.asyncio
async def test_get_relation_count_parses_agtype() -> None:
    with patch("mnemosine.db.stats.age_execute", new_callable=AsyncMock) as mock_age:
        mock_age.return_value = [{"n": "42::integer"}]
        result = await get_relation_count("some-graph-id")
    assert result == 42


@pytest.mark.asyncio
async def test_get_relation_count_returns_zero_for_empty_graph() -> None:
    with patch("mnemosine.db.stats.age_execute", new_callable=AsyncMock) as mock_age:
        mock_age.return_value = []
        result = await get_relation_count("some-graph-id")
    assert result == 0


@pytest.mark.asyncio
async def test_get_job_stats_maps_recent_jobs_correctly() -> None:
    import uuid

    job_id = uuid.uuid4()
    created = datetime(2026, 3, 17, 10, 0, 0, tzinfo=UTC)
    completed = datetime(2026, 3, 17, 10, 5, 0, tzinfo=UTC)
    mock_rows = [
        {
            "id": job_id,
            "file_name": "contracts.txt",
            "status": "completed",
            "created_at": created,
            "completed_at": completed,
            "result": {"entities_created": 41, "relations_created": 28},
        }
    ]
    mock_count = {"n": 1}
    with (
        patch("mnemosine.db.stats.fetch_all", new_callable=AsyncMock) as mock_fetch,
        patch("mnemosine.db.stats.fetch_one", new_callable=AsyncMock) as mock_one,
    ):
        mock_fetch.return_value = mock_rows
        mock_one.return_value = mock_count
        job_count, recent_jobs = await get_job_stats("some-graph-id")
    assert job_count == 1
    assert len(recent_jobs) == 1
    assert recent_jobs[0].file_name == "contracts.txt"
    assert recent_jobs[0].entities_created == 41
    assert recent_jobs[0].completed_at == completed.isoformat()


@pytest.mark.asyncio
async def test_get_job_stats_handles_null_result_and_completed_at() -> None:
    import uuid

    job_id = uuid.uuid4()
    created = datetime(2026, 3, 17, 10, 0, 0, tzinfo=UTC)
    mock_rows = [
        {
            "id": job_id,
            "file_name": "manual.pdf",
            "status": "failed",
            "created_at": created,
            "completed_at": None,
            "result": None,
        }
    ]
    mock_count = {"n": 0}
    with (
        patch("mnemosine.db.stats.fetch_all", new_callable=AsyncMock) as mock_fetch,
        patch("mnemosine.db.stats.fetch_one", new_callable=AsyncMock) as mock_one,
    ):
        mock_fetch.return_value = mock_rows
        mock_one.return_value = mock_count
        job_count, recent_jobs = await get_job_stats("some-graph-id")
    assert job_count == 0
    assert recent_jobs[0].completed_at is None
    assert recent_jobs[0].entities_created is None
    assert recent_jobs[0].relations_created is None
