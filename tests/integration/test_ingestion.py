from __future__ import annotations

import asyncio

import pytest
from httpx import AsyncClient


@pytest.mark.integration
async def test_full_ingestion_flow(client: AsyncClient) -> None:
    with open("tests/fixtures/medical_ontology.yaml") as f:
        ontology = f.read()

    resp = await client.post("/graphs", json={
        "name": "test-graph",
        "llm_config": {
            "extraction": {"provider": "openai", "base_url": "https://api.openai.com/v1",
                           "model": "gpt-4o-mini", "api_key": "test"},
            "embedding": {"provider": "openai", "base_url": "https://api.openai.com/v1",
                          "model": "text-embedding-3-small", "api_key": "test"},
        },
    })
    assert resp.status_code == 201
    api_key = resp.json()["api_key"]
    graph_id = resp.json()["graph_id"]
    headers = {"X-API-Key": api_key}

    resp = await client.put(f"/graphs/{graph_id}/ontology",
                            json={"yaml_content": ontology}, headers=headers)
    assert resp.status_code == 200

    resp = await client.post(f"/graphs/{graph_id}/ingest",
                             json={"text": "Mario Rossi ha una diagnosi di asma bronchiale."},
                             headers=headers)
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    for _ in range(30):
        await asyncio.sleep(1)
        resp = await client.get(f"/jobs/{job_id}", headers=headers)
        if resp.json()["status"] in ("completed", "failed"):
            break

    assert resp.json()["status"] == "completed"
