# Integration Tests (Hurl + Docker Compose) Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace broken pytest integration tests with hurl HTTP tests that run against a full Docker Compose stack including a FastAPI LLM mock.

**Architecture:** A `docker-compose.test.yml` spins up postgres, redis, llm-mock, api, and worker. Hurl files in `tests/integration/http/` drive HTTP assertions against the live API on port 8001. A tiny FastAPI stub at `tests/integration/llm_mock/` returns canned extraction and embedding responses so tests are fully offline and deterministic.

**Tech Stack:** Hurl (CLI HTTP test runner), Docker Compose v2, FastAPI (llm mock), python:3.12-slim.

**Design doc:** `docs/plans/2026-02-27-integration-tests-design.md`

**Prerequisites (host machine):**
- `hurl` installed: `brew install hurl` (macOS) or https://hurl.dev/docs/installation.html
- Docker Desktop running with Compose v2 (`docker compose version` ≥ 2.1.0)

---

### Task 1: Delete old integration test files

**Files:**
- Delete: `tests/integration/__init__.py`
- Delete: `tests/integration/conftest.py`
- Delete: `tests/integration/test_ingestion.py`
- Delete: `tests/integration/test_query.py`

**Step 1: Remove the files**

```bash
rm tests/integration/__init__.py \
   tests/integration/conftest.py \
   tests/integration/test_ingestion.py \
   tests/integration/test_query.py
```

**Step 2: Verify unit tests still pass (they must not depend on these files)**

```bash
task test
```

Expected: all unit tests PASS.

**Step 3: Commit**

```bash
git add -A tests/integration/
git commit -m "chore: remove broken pytest integration tests"
```

---

### Task 2: Create the LLM mock

**Files:**
- Create: `tests/integration/llm_mock/main.py`
- Create: `tests/integration/llm_mock/Dockerfile`

**Context:** LiteLLM (used by the worker) calls `POST /v1/chat/completions` for extraction and `POST /v1/embeddings` for vector embedding. Both must return valid OpenAI-format responses. The embedding vector must be non-zero (1536-dim with value 0.1) — pgvector's cosine distance is undefined for the zero vector.

**Step 1: Create `tests/integration/llm_mock/main.py`**

```python
from __future__ import annotations

import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()

_CANNED_EXTRACTION = json.dumps({
    "entities": [
        {
            "id": "patient_1",
            "name": "Mario Rossi",
            "class": "Patient",
            "text_span": "Mario Rossi",
            "properties": {},
        }
    ],
    "relations": [],
})

_EMBEDDING = [0.1] * 1536


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/chat/completions")
async def chat_completions(request: Request) -> JSONResponse:
    return JSONResponse({
        "id": "mock-completion",
        "object": "chat.completion",
        "model": "mock",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": _CANNED_EXTRACTION},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    })


@app.post("/v1/embeddings")
async def embeddings(request: Request) -> JSONResponse:
    return JSONResponse({
        "object": "list",
        "model": "mock",
        "data": [{"object": "embedding", "index": 0, "embedding": _EMBEDDING}],
        "usage": {"prompt_tokens": 0, "total_tokens": 0},
    })
```

**Step 2: Create `tests/integration/llm_mock/Dockerfile`**

```dockerfile
FROM python:3.12-slim

RUN pip install --no-cache-dir fastapi uvicorn[standard]

COPY main.py .

EXPOSE 8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
```

**Step 3: Verify the mock builds and responds correctly**

```bash
docker build -t llm-mock-test tests/integration/llm_mock/
docker run --rm -d -p 8080:8080 --name llm-mock-test llm-mock-test
curl -s http://localhost:8080/health
# Expected: {"status":"ok"}
curl -s -X POST http://localhost:8080/v1/embeddings \
  -H "Content-Type: application/json" \
  -d '{"input": ["test"], "model": "mock"}'
# Expected: {"object":"list","model":"mock","data":[{"object":"embedding","index":0,"embedding":[0.1,...]}],...}
docker stop llm-mock-test
```

**Step 4: Commit**

```bash
git add tests/integration/llm_mock/
git commit -m "feat: add FastAPI LLM mock for integration tests"
```

---

### Task 3: Rewrite docker-compose.test.yml

**Files:**
- Modify: `docker-compose.test.yml` (full rewrite)

**Context:**
- Old file had only `postgres` (apache/age image, port 5433) and `redis` (port 6380).
- New file adds `llm-mock`, `api` (port 8001), `worker`.
- Use the same postgres image as dev (`ghcr.io/mogui/postgres-pgvector-age:18`) — it has both pgvector AND AGE. The old `apache/age:PG16_latest` image lacks pgvector.
- The api CMD already runs `mnemosine.db.init` (migrations) before starting uvicorn, so worker depending on `api: service_healthy` guarantees migrations are applied.
- Healthchecks use Python's `urllib.request` — the image has Python but not `curl`.

**Step 1: Overwrite `docker-compose.test.yml`**

```yaml
services:
  postgres:
    image: ghcr.io/mogui/postgres-pgvector-age:18
    tmpfs:
      - /var/lib/postgresql/data
    environment:
      POSTGRES_USER: mnemosine_test
      POSTGRES_PASSWORD: mnemosine_test
      POSTGRES_DB: mnemosine_test
    ports:
      - "5433:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U mnemosine_test"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    tmpfs:
      - /data
    ports:
      - "6380:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5

  llm-mock:
    build: tests/integration/llm_mock
    healthcheck:
      test:
        - CMD
        - python
        - -c
        - "import urllib.request; urllib.request.urlopen('http://localhost:8080/health')"
      interval: 5s
      timeout: 3s
      retries: 5

  api:
    build: .
    ports:
      - "8001:8000"
    environment:
      DATABASE_URL: postgresql://mnemosine_test:mnemosine_test@postgres:5432/mnemosine_test
      REDIS_URL: redis://redis:6379/0
      LOG_FORMAT: json
      MASTER_KEY: secret
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
      llm-mock:
        condition: service_healthy
    healthcheck:
      test:
        - CMD
        - python
        - -c
        - "import urllib.request; urllib.request.urlopen('http://localhost:8000/ready')"
      interval: 5s
      timeout: 5s
      retries: 12
      start_period: 30s

  worker:
    build: .
    command: uv run celery -A mnemosine.ingestion.pipeline worker --loglevel=info
    environment:
      DATABASE_URL: postgresql://mnemosine_test:mnemosine_test@postgres:5432/mnemosine_test
      REDIS_URL: redis://redis:6379/0
      LOG_FORMAT: json
      MASTER_KEY: secret
    depends_on:
      api:
        condition: service_healthy
```

**Step 2: Verify the stack starts cleanly**

```bash
docker compose -f docker-compose.test.yml up -d --build --wait
```

Expected: exits 0, all services healthy. If any service fails healthcheck, inspect with `docker compose -f docker-compose.test.yml logs <service>`.

**Step 3: Tear down**

```bash
docker compose -f docker-compose.test.yml down
```

**Step 4: Commit**

```bash
git add docker-compose.test.yml
git commit -m "feat: rebuild docker-compose.test.yml with full stack for hurl tests"
```

---

### Task 4: Update Taskfile — replace test:int with test:http

**Files:**
- Modify: `Taskfile.yml`

**Context:** Replace the `test:int` task (which ran pytest against the now-deleted integration tests) with `test:http` (which spins up the compose stack, runs hurl, tears down). `defer` ensures compose down runs even if hurl exits with a non-zero code.

**Step 1: Edit `Taskfile.yml` — replace the `test:int` block**

Old block to remove:
```yaml
  test:int:
    desc: "Run integration tests (requires Docker)"
    cmds:
      - uv run pytest tests/integration/ -v -m integration
```

New block:
```yaml
  test:http:
    desc: "Run hurl integration tests against full Docker stack"
    cmds:
      - defer: docker compose -f docker-compose.test.yml down
      - docker compose -f docker-compose.test.yml up -d --build --wait
      - hurl --variable base_url=http://localhost:8001 --variable master_key=secret tests/integration/http/*.hurl --test
```

**Step 2: Commit**

```bash
git add Taskfile.yml
git commit -m "chore: replace test:int with test:http (hurl) in Taskfile"
```

---

### Task 5: Write 01_health.hurl and smoke-test the stack

**Files:**
- Create: `tests/integration/http/01_health.hurl`

**Step 1: Create `tests/integration/http/01_health.hurl`**

```hurl
GET {{base_url}}/health
HTTP 200
[Asserts]
jsonpath "$.status" == "ok"

GET {{base_url}}/ready
HTTP 200
[Asserts]
jsonpath "$.status" == "ok"
```

**Step 2: Run the test (stack spins up, hurl runs, stack tears down)**

```bash
task test:http
```

Expected output ends with:
```
tests/integration/http/01_health.hurl: Success (2 request(s) in ...ms)
```

If the stack takes too long to become healthy, increase `retries` on the api healthcheck in `docker-compose.test.yml`.

**Step 3: Commit**

```bash
git add tests/integration/http/01_health.hurl
git commit -m "test: add hurl health check smoke test"
```

---

### Task 6: Write 02_lifecycle.hurl — full happy path

**Files:**
- Create: `tests/integration/http/02_lifecycle.hurl`

**Context:** This test exercises the full flow: create graph → create API key → bind key → upload ontology → ingest text → poll job to completion → query → cleanup. The LLM mock returns canned responses, so ingestion always produces one entity (patient_1 / Mario Rossi). The worker processes the job asynchronously; hurl retries the job status poll up to 30 times (30 seconds max).

The `llm_config.base_url` is set to `http://llm-mock:8080/v1` — the internal Docker network address that the worker uses to reach the mock.

**Step 1: Create `tests/integration/http/02_lifecycle.hurl`**

```hurl
# ── 1. Create graph ───────────────────────────────────────────────────────────
POST {{base_url}}/graphs
X-Master-Key: {{master_key}}
Content-Type: application/json
{
  "name": "test-graph",
  "llm_config": {
    "extraction": {
      "provider": "openai",
      "base_url": "http://llm-mock:8080/v1",
      "model": "gpt-4o-mini",
      "api_key": "test"
    },
    "embedding": {
      "provider": "openai",
      "base_url": "http://llm-mock:8080/v1",
      "model": "text-embedding-3-small",
      "api_key": "test"
    }
  }
}
HTTP 201
[Captures]
graph_id: jsonpath "$.graph_id"

# ── 2. Create API key ─────────────────────────────────────────────────────────
POST {{base_url}}/api-keys
X-Master-Key: {{master_key}}
Content-Type: application/json
{"name": "test-key"}
HTTP 201
[Captures]
api_key: jsonpath "$.key"

# ── 3. Bind key to graph as writer ────────────────────────────────────────────
POST {{base_url}}/role-bindings
X-Master-Key: {{master_key}}
Content-Type: application/json
{
  "api_key": "{{api_key}}",
  "graph_id": "{{graph_id}}",
  "role": "writer"
}
HTTP 201

# ── 4. Upload ontology ────────────────────────────────────────────────────────
PUT {{base_url}}/graphs/{{graph_id}}/ontology
X-API-Key: {{api_key}}
Content-Type: application/json
{
  "yaml_content": "meta:\n  name: medical\n  description: test\n  version: '1.0'\n  language: it\nclasses:\n  Patient:\n    description: A patient\n    examples: []\n    properties:\n      - name: name\n        type: string\n        required: true\nrelations: {}"
}
HTTP 200
[Asserts]
jsonpath "$.status" == "ok"

# ── 5. Ingest text ────────────────────────────────────────────────────────────
POST {{base_url}}/graphs/{{graph_id}}/ingest
X-API-Key: {{api_key}}
Content-Type: application/json
{"text": "Mario Rossi ha una diagnosi di asma bronchiale."}
HTTP 202
[Captures]
job_id: jsonpath "$.job_id"

# ── 6. Poll until job completes (max 30 s) ────────────────────────────────────
GET {{base_url}}/jobs/{{job_id}}
X-API-Key: {{api_key}}
[Options]
retry: 30
retry-interval: 1000
HTTP 200
[Asserts]
jsonpath "$.status" == "completed"

# ── 7. Query the graph ────────────────────────────────────────────────────────
POST {{base_url}}/graphs/{{graph_id}}/query
X-API-Key: {{api_key}}
Content-Type: application/json
{
  "query": "chi e Mario Rossi",
  "strategy": "khop",
  "generate": false,
  "output_format": "json"
}
HTTP 200

# ── 8. Delete graph (cleanup) ─────────────────────────────────────────────────
DELETE {{base_url}}/graphs/{{graph_id}}
X-Master-Key: {{master_key}}
HTTP 204
```

**Step 2: Run the full test suite**

```bash
task test:http
```

Expected output:
```
tests/integration/http/01_health.hurl: Success (2 request(s) in ...ms)
tests/integration/http/02_lifecycle.hurl: Success (8 request(s) in ...ms)
```

**Debugging tips if 02_lifecycle.hurl fails:**

- *Job stays in `pending`/`running` forever:* Worker isn't processing. Check `docker compose -f docker-compose.test.yml logs worker`. The worker depends on `api: service_healthy` but the job might be queued before worker starts — increase `retry` in step 6 or add a startup delay.
- *Extraction returns empty entities:* Check `docker compose -f docker-compose.test.yml logs worker` for LLM call errors. Ensure llm-mock is reachable at `http://llm-mock:8080/v1/chat/completions` from inside the worker container.
- *Query returns 500:* Check `docker compose -f docker-compose.test.yml logs api` for stack trace.
- *403 on job status:* The role binding or api_key capture failed. Check step 3 response manually with `hurl --verbose`.

**Step 3: Commit**

```bash
git add tests/integration/http/02_lifecycle.hurl
git commit -m "test: add hurl lifecycle integration test (ingest + query)"
```

---

### Task 7: Final verification

**Step 1: Run unit tests to confirm nothing regressed**

```bash
task test
```

Expected: all PASS.

**Step 2: Run full integration suite from scratch**

```bash
task test:http
```

Expected: both hurl files PASS, compose stack is torn down automatically.

**Step 3: Commit (if any fixes were needed during verification)**

Only commit if you made changes. Use:
```bash
git commit -m "fix: <describe what you fixed>"
```
