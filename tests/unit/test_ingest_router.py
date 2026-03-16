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


# --- Multipart file upload tests ---

# Create a module-level client for the multipart tests, following
# the same env/mock setup used elsewhere in this test module.

with patch.dict(os.environ, {"MASTER_KEY": "secret"}):
    from mnemosine.api.main import app

    client = TestClient(app)


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.ingest.ingest_task")
@patch("mnemosine.api.routers.ingest.execute", new_callable=AsyncMock)
@patch("mnemosine.api.routers.ingest.fetch_one", new_callable=AsyncMock)
def test_ingest_multipart_creates_job(
    mock_fetch: AsyncMock,
    mock_exec: AsyncMock,
    mock_task: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_fetch.return_value = {"llm_config": {"extraction": {}, "embedding": {}}}
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        files={"file": ("notes.txt", b"Hello world", "text/plain")},
        headers=HEADERS,
    )
    assert resp.status_code == 202
    data = resp.json()
    assert "job_id" in data
    mock_task.delay.assert_called_once()


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
def test_ingest_rejects_unsupported_extension(mock_perm: AsyncMock) -> None:
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        files={"file": ("photo.png", b"fake image data", "image/png")},
        headers=HEADERS,
    )
    assert resp.status_code == 422


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
def test_ingest_rejects_empty_file(mock_perm: AsyncMock) -> None:
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        files={"file": ("empty.txt", b"", "text/plain")},
        headers=HEADERS,
    )
    assert resp.status_code == 422


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
def test_ingest_accepts_md_file(mock_perm: AsyncMock) -> None:
    with (
        patch("mnemosine.api.routers.ingest.ingest_task"),
        patch("mnemosine.api.routers.ingest.execute", new_callable=AsyncMock),
        patch(
            "mnemosine.api.routers.ingest.fetch_one",
            new_callable=AsyncMock,
            return_value={"llm_config": {"extraction": {}, "embedding": {}}},
        ),
    ):
        resp = client.post(
            f"/graphs/{GRAPH_ID}/ingest",
            files={"file": ("readme.md", b"# Hello", "text/markdown")},
            headers=HEADERS,
        )
    assert resp.status_code == 202
    assert "job_id" in resp.json()


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
def test_ingest_rejects_invalid_utf8(mock_perm: AsyncMock) -> None:
    """POST /graphs/{graph_id}/ingest returns 422 for non-UTF-8 content."""
    invalid_bytes = b"\xff\xfe\x80\x81"
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        files={"file": ("bad.txt", invalid_bytes, "text/plain")},
        headers=HEADERS,
    )
    assert resp.status_code == 422
    assert "UTF-8" in resp.json()["detail"]


# --- Metadata validation tests ---


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.ingest.ingest_task")
@patch("mnemosine.api.routers.ingest.execute", new_callable=AsyncMock)
@patch(
    "mnemosine.api.routers.ingest.fetch_one",
    new_callable=AsyncMock,
    return_value={"llm_config": {"extraction": {}, "embedding": {}}},
)
def test_ingest_passes_metadata_to_task(
    mock_fetch: AsyncMock,
    mock_exec: AsyncMock,
    mock_task: object,
    mock_perm: AsyncMock,
) -> None:
    """metadata dict is normalized and passed as 5th arg to ingest_task.delay."""
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        data={"metadata": '{"tenant": "acme"}'},
        files={"file": ("notes.txt", b"Hello world", "text/plain")},
        headers=HEADERS,
    )
    assert resp.status_code == 202
    call_args = mock_task.delay.call_args[0]
    # 5th positional arg is normalized metadata
    assert call_args[4] == {"tenant": ["acme"]}


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
def test_ingest_rejects_malformed_metadata_json(mock_perm: AsyncMock) -> None:
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        data={"metadata": "not-json"},
        files={"file": ("notes.txt", b"Hello world", "text/plain")},
        headers=HEADERS,
    )
    assert resp.status_code == 422
    assert "valid JSON" in resp.json()["detail"]


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
def test_ingest_rejects_non_dict_metadata(mock_perm: AsyncMock) -> None:
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        data={"metadata": "[1, 2, 3]"},
        files={"file": ("notes.txt", b"Hello world", "text/plain")},
        headers=HEADERS,
    )
    assert resp.status_code == 422
    assert "JSON object" in resp.json()["detail"]


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
def test_ingest_rejects_invalid_metadata_value_type(mock_perm: AsyncMock) -> None:
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        data={"metadata": '{"tenant": 42}'},
        files={"file": ("notes.txt", b"Hello world", "text/plain")},
        headers=HEADERS,
    )
    assert resp.status_code == 422
    assert "strings or arrays of strings" in resp.json()["detail"]


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
def test_ingest_rejects_invalid_metadata_key_chars(mock_perm: AsyncMock) -> None:
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        data={"metadata": '{"bad-key!": "v"}'},
        files={"file": ("notes.txt", b"Hello world", "text/plain")},
        headers=HEADERS,
    )
    assert resp.status_code == 422
    assert "invalid characters" in resp.json()["detail"]


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
def test_ingest_rejects_reserved_metadata_key(mock_perm: AsyncMock) -> None:
    for reserved_key in ("id", "name", "_description"):
        resp = client.post(
            f"/graphs/{GRAPH_ID}/ingest",
            data={"metadata": f'{{"{reserved_key}": "v"}}'},
            files={"file": ("notes.txt", b"Hello world", "text/plain")},
            headers=HEADERS,
        )
        assert resp.status_code == 422, f"Expected 422 for reserved key '{reserved_key}'"
        assert "reserved" in resp.json()["detail"]


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.ingest.ingest_task")
@patch("mnemosine.api.routers.ingest.execute", new_callable=AsyncMock)
@patch(
    "mnemosine.api.routers.ingest.fetch_one",
    new_callable=AsyncMock,
    return_value={"llm_config": {"extraction": {}, "embedding": {}}},
)
def test_ingest_normalizes_array_values(
    mock_fetch: AsyncMock,
    mock_exec: AsyncMock,
    mock_task: object,
    mock_perm: AsyncMock,
) -> None:
    """Both scalar and array metadata values are normalized to list."""
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        data={"metadata": '{"tenant": ["acme", "globex"], "source": "doc-1"}'},
        files={"file": ("notes.txt", b"Hello world", "text/plain")},
        headers=HEADERS,
    )
    assert resp.status_code == 202
    call_args = mock_task.delay.call_args[0]
    assert call_args[4] == {"tenant": ["acme", "globex"], "source": ["doc-1"]}
