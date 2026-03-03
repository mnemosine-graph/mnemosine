from __future__ import annotations

import os
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

GRAPH_ID = "00000000-0000-0000-0000-000000000001"
HEADERS = {"x-api-key": "test-key"}


def test_list_jobs_returns_jobs_for_graph() -> None:
    """GET /graphs/{graph_id}/jobs returns job records for the graph."""
    fake_jobs = [
        {
            "id": "job-1",
            "graph_id": GRAPH_ID,
            "status": "completed",
            "created_at": "2026-03-01T00:00:00",
            "completed_at": "2026-03-01T00:01:00",
            "result": None,
            "error": None,
        },
        {
            "id": "job-2",
            "graph_id": GRAPH_ID,
            "status": "running",
            "created_at": "2026-03-02T00:00:00",
            "completed_at": None,
            "result": None,
            "error": None,
        },
    ]
    with (
        patch(
            "mnemosine.api.deps.fetch_all",
            new_callable=AsyncMock,
            return_value=[{"role": "writer"}],
        ),
        patch(
            "mnemosine.api.routers.ingest.fetch_all",
            new_callable=AsyncMock,
            return_value=fake_jobs,
        ),
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        from mnemosine.api.main import app

        client = TestClient(app)
        response = client.get(f"/graphs/{GRAPH_ID}/jobs", headers=HEADERS)

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["id"] == "job-1"
    assert data[1]["status"] == "running"


def test_list_jobs_returns_empty_list() -> None:
    """GET /graphs/{graph_id}/jobs returns empty list when no jobs exist."""
    with (
        patch(
            "mnemosine.api.deps.fetch_all",
            new_callable=AsyncMock,
            return_value=[{"role": "writer"}],
        ),
        patch(
            "mnemosine.api.routers.ingest.fetch_all",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        from mnemosine.api.main import app

        client = TestClient(app)
        response = client.get(f"/graphs/{GRAPH_ID}/jobs", headers=HEADERS)

    assert response.status_code == 200
    assert response.json() == []
