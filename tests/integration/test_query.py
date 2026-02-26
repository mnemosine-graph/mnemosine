from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.integration
async def test_query_returns_subgraph(client: AsyncClient) -> None:
    # This test assumes a graph with data has been set up by test_ingestion
    pass  # Full end-to-end test requires a running Celery worker
