# Integration Tests Design — Hurl + Docker Compose

**Date:** 2026-02-27
**Status:** Approved

---

## Problem

The existing `tests/integration/` tests are broken by design:
- `docker-compose.test.yml` only spins up postgres and redis — no api or worker.
- Tests use httpx ASGI in-process transport, so Celery tasks never actually run.
- The ingestion test polls for job completion that can never happen.

## Solution

Replace the broken pytest integration tests with:
- A **full Docker Compose test stack** (postgres, redis, llm-mock, api, worker).
- **Hurl** (`.hurl`) files for black-box HTTP testing against the live stack.
- A **tiny FastAPI LLM stub** that returns canned extraction/embedding responses, making tests fully offline and deterministic.

---

## File Structure

```
tests/
└── integration/
    ├── http/
    │   ├── 01_health.hurl      # GET /health, GET /ready
    │   └── 02_lifecycle.hurl   # create → ingest → query → cleanup
    └── llm_mock/
        ├── main.py             # FastAPI OpenAI-compatible stub
        └── Dockerfile          # python:3.12-slim + fastapi + uvicorn
```

Deleted: `tests/integration/conftest.py`, `test_ingestion.py`, `test_query.py`, `__init__.py`.

---

## Docker Compose Test Stack

**File:** `docker-compose.test.yml` (full rewrite)

| Service | Image / Build | Notes |
|---|---|---|
| `postgres` | `ghcr.io/mogui/postgres-pgvector-age:18` | tmpfs data, port 5433 |
| `redis` | `redis:7-alpine` | tmpfs data, port 6380 |
| `llm-mock` | `tests/integration/llm_mock` | internal only, port 8080 |
| `api` | root `Dockerfile` | port 8001:8000; depends on postgres/redis/llm-mock healthy |
| `worker` | root `Dockerfile` | celery command; depends on `api: service_healthy` |

The api `CMD` already runs `mnemosine.db.init` before uvicorn, so migrations are guaranteed before the worker starts.

`MASTER_KEY=secret` is hardcoded in the test compose (test environment only).

---

## LLM Mock

**File:** `tests/integration/llm_mock/main.py`

Serves two endpoints in OpenAI-compatible format:

- `POST /v1/chat/completions` — returns a canned `ExtractionOutput` as JSON string in the message content:
  ```json
  {"entities": [{"id": "e1", "name": "Mario Rossi", "class": "Patient",
                 "text_span": "Mario Rossi", "properties": {}}],
   "relations": []}
  ```
- `POST /v1/embeddings` — returns a 1536-dim zero vector.

No auth validation. The graph's `llm_config.base_url` is set to `http://llm-mock:8080/v1` in the hurl tests so the worker reaches the mock via the Docker internal network.

---

## Hurl Tests

Variables passed at runtime via `--variable`:
- `base_url` = `http://localhost:8001`
- `master_key` = `secret`

### 01_health.hurl
- `GET {{base_url}}/health` → HTTP 200, `jsonpath "$.status" == "ok"`
- `GET {{base_url}}/ready` → HTTP 200

### 02_lifecycle.hurl
Full happy-path sequence using hurl captures:

1. `POST /graphs` (X-Master-Key) → 201, capture `graph_id`
2. `POST /api-keys` (X-Master-Key) → 201, capture `api_key`
3. `POST /role-bindings` (X-Master-Key) → 201, bind key to graph as `writer`
4. `PUT /graphs/{graph_id}/ontology` (X-API-Key) → 200
5. `POST /graphs/{graph_id}/ingest` (X-API-Key) → 202, capture `job_id`
6. `GET /jobs/{job_id}` (X-API-Key) with `retry: 30`, `retry-interval: 1000ms` → assert `status == "completed"`
7. `POST /graphs/{graph_id}/query` (X-API-Key, `output_format: "json"`) → 200
8. `DELETE /graphs/{graph_id}` (X-Master-Key) → 204

---

## Taskfile

Replace `test:int` with:

```yaml
test:http:
  desc: "Run hurl integration tests against full Docker stack"
  cmds:
    - docker compose -f docker-compose.test.yml up -d --build --wait
    - defer: docker compose -f docker-compose.test.yml down
    - hurl --variable base_url=http://localhost:8001 --variable master_key=secret
        tests/integration/http/*.hurl --test
```

`--wait` blocks until all service healthchecks pass. `defer` ensures the stack is torn down even if hurl exits with an error.

---

## What Is Not Covered

- Auth failure cases (401, 403) — these are already covered by unit tests.
- Query result content assertions — the mock returns a deterministic empty graph; asserting HTTP 200 and valid JSON shape is sufficient for integration coverage.
- Multi-graph isolation — out of scope for v1 integration tests.
