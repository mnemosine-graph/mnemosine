# Mnemosine Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Costruire Mnemosine, un servizio standalone FastAPI+Celery per la creazione e interrogazione di knowledge graph tramite LLM, deployabile via Docker Compose.

**Architecture:** Un'istanza serve più knowledge graph isolati (AGE named graphs + pgvector con graph_id). L'ingestion è asincrona via Celery+Redis. Il retrieval supporta tre strategy (khop, hybrid, PCST) con formatter estendibili.

**Tech Stack:** Python 3.12, FastAPI, Celery, Redis, PostgreSQL 16 + Apache AGE + pgvector, LiteLLM, asyncpg, Pydantic v2, pytest, pcst-fast, tiktoken.

**Design doc:** `docs/plans/2026-02-25-mnemosine-design.md`

---

## Task 1: Project scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `Dockerfile`
- Create: `docker-compose.yml`
- Create: `docker-compose.test.yml`
- Create: `mnemosine/__init__.py`
- Create: `mnemosine/api/__init__.py`
- Create: `mnemosine/ingestion/__init__.py`
- Create: `mnemosine/retrieval/__init__.py`
- Create: `mnemosine/retrieval/strategies/__init__.py`
- Create: `mnemosine/retrieval/formatters/__init__.py`
- Create: `mnemosine/db/__init__.py`
- Create: `mnemosine/llm/__init__.py`
- Create: `mnemosine/models/__init__.py`
- Create: `tests/__init__.py`
- Create: `tests/unit/__init__.py`
- Create: `tests/integration/__init__.py`

**Step 1: Crea pyproject.toml**

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "mnemosine"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.32.0",
    "celery[redis]>=5.4.0",
    "asyncpg>=0.30.0",
    "psycopg2-binary>=2.9.0",
    "pgvector>=0.3.0",
    "litellm>=1.55.0",
    "pydantic>=2.10.0",
    "pydantic-settings>=2.7.0",
    "pyyaml>=6.0.0",
    "jsonschema>=4.23.0",
    "tiktoken>=0.8.0",
    "pcst-fast>=1.0.7",
    "numpy>=2.0.0",
    "networkx>=3.4.0",
    "cryptography>=43.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.3.0",
    "pytest-asyncio>=0.24.0",
    "pytest-mock>=3.14.0",
    "pytest-recording>=0.13.0",
    "httpx>=0.28.0",
    "vcrpy>=6.0.0",
]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

**Step 2: Crea Dockerfile**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install -e ".[dev]"

COPY . .

CMD ["uvicorn", "mnemosine.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Step 3: Crea docker-compose.yml**

```yaml
services:
  postgres:
    image: apache/age:PG16_latest
    environment:
      POSTGRES_USER: mnemosine
      POSTGRES_PASSWORD: mnemosine
      POSTGRES_DB: mnemosine
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U mnemosine"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5

  api:
    build: .
    ports:
      - "8000:8000"
    environment:
      DATABASE_URL: postgresql://mnemosine:mnemosine@postgres:5432/mnemosine
      REDIS_URL: redis://redis:6379/0
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy

  worker:
    build: .
    command: celery -A mnemosine.ingestion.pipeline worker --loglevel=info
    environment:
      DATABASE_URL: postgresql://mnemosine:mnemosine@postgres:5432/mnemosine
      REDIS_URL: redis://redis:6379/0
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy

volumes:
  postgres_data:
```

**Step 4: Crea docker-compose.test.yml**

```yaml
services:
  postgres:
    image: apache/age:PG16_latest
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
    ports:
      - "6380:6379"
```

**Step 5: Crea tutti i file `__init__.py` vuoti**

```bash
mkdir -p mnemosine/{api/routers,ingestion,retrieval/{strategies,formatters},db,llm,models}
mkdir -p tests/{unit,integration}
touch mnemosine/__init__.py \
      mnemosine/api/__init__.py \
      mnemosine/api/routers/__init__.py \
      mnemosine/ingestion/__init__.py \
      mnemosine/retrieval/__init__.py \
      mnemosine/retrieval/strategies/__init__.py \
      mnemosine/retrieval/formatters/__init__.py \
      mnemosine/db/__init__.py \
      mnemosine/llm/__init__.py \
      mnemosine/models/__init__.py \
      tests/__init__.py \
      tests/unit/__init__.py \
      tests/integration/__init__.py
```

**Step 6: Verifica installazione**

```bash
pip install -e ".[dev]"
python -c "import mnemosine; print('ok')"
```
Expected: `ok`

**Step 7: Commit**

```bash
git init
git add .
git commit -m "chore: project scaffolding"
```

---

## Task 2: Configurazione e modelli Pydantic

**Files:**
- Create: `mnemosine/config.py`
- Create: `mnemosine/models/ontology.py`
- Create: `mnemosine/models/graph.py`
- Create: `mnemosine/models/extraction.py`
- Create: `mnemosine/models/query.py`
- Test: `tests/unit/test_models.py`

**Step 1: Scrivi i test**

```python
# tests/unit/test_models.py
import pytest
from mnemosine.models.ontology import Ontology
from mnemosine.models.extraction import ExtractionOutput
from mnemosine.models.query import QueryRequest


def test_ontology_parses_valid_yaml():
    yaml_str = """
meta:
  name: test
  description: Test ontology
  version: "1.0.0"
  language: en
classes:
  Person:
    description: A person
    properties:
      - name: id
        type: string
        required: true
      - name: name
        type: string
        required: true
relations:
  knows:
    description: Person knows another person
    domain: [Person]
    range: [Person]
"""
    ont = Ontology.from_yaml(yaml_str)
    assert ont.meta.name == "test"
    assert "Person" in ont.classes
    assert "knows" in ont.relations


def test_ontology_rejects_missing_id_property():
    yaml_str = """
meta:
  name: test
  description: d
  version: "1.0.0"
  language: en
classes:
  Person:
    description: A person
    properties:
      - name: name
        type: string
        required: true
relations: {}
"""
    with pytest.raises(ValueError, match="id"):
        Ontology.from_yaml(yaml_str)


def test_extraction_output_valid():
    data = {
        "entities": [
            {"id": "person_mario", "name": "Mario", "class": "Person",
             "text_span": "Mario", "properties": {}}
        ],
        "relations": [
            {"relation": "knows", "from_id": "person_mario", "to_id": "person_mario"}
        ]
    }
    out = ExtractionOutput.model_validate(data)
    assert len(out.entities) == 1
    assert len(out.relations) == 1


def test_query_request_defaults():
    req = QueryRequest(query="chi è Mario?")
    assert req.strategy == "hybrid"
    assert req.output_format == "json"
    assert req.generate is True
```

**Step 2: Verifica che i test falliscano**

```bash
pytest tests/unit/test_models.py -v
```
Expected: `ModuleNotFoundError`

**Step 3: Implementa config.py**

```python
# mnemosine/config.py
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://mnemosine:mnemosine@localhost:5432/mnemosine"
    redis_url: str = "redis://localhost:6379/0"

    model_config = {"env_file": ".env"}


settings = Settings()
```

**Step 4: Implementa models/ontology.py**

```python
# mnemosine/models/ontology.py
from __future__ import annotations
from pydantic import BaseModel, model_validator
import yaml


class OntologyMeta(BaseModel):
    name: str
    description: str
    version: str
    language: str


class OntologyProperty(BaseModel):
    name: str
    type: str
    required: bool = False
    description: str | None = None
    example: str | None = None


class OntologyClass(BaseModel):
    description: str
    examples: list[str] = []
    properties: list[OntologyProperty]

    @model_validator(mode="after")
    def check_reserved_properties(self) -> OntologyClass:
        names = [p.name for p in self.properties]
        if "id" not in names:
            raise ValueError("Every class must declare an 'id' property")
        if "name" not in names:
            raise ValueError("Every class must declare a 'name' property")
        return self


class OntologyRelation(BaseModel):
    description: str
    domain: list[str]
    range: list[str]
    examples: list[str] = []


class Ontology(BaseModel):
    meta: OntologyMeta
    classes: dict[str, OntologyClass]
    relations: dict[str, OntologyRelation]

    @classmethod
    def from_yaml(cls, yaml_str: str) -> Ontology:
        data = yaml.safe_load(yaml_str)
        return cls.model_validate(data)

    def to_yaml(self) -> str:
        return yaml.dump(self.model_dump(), allow_unicode=True)
```

**Step 5: Implementa models/graph.py**

```python
# mnemosine/models/graph.py
from __future__ import annotations
import uuid
from datetime import datetime
from pydantic import BaseModel


class LLMProviderConfig(BaseModel):
    provider: str
    base_url: str
    model: str
    api_key: str


class LLMConfig(BaseModel):
    extraction: LLMProviderConfig
    embedding: LLMProviderConfig


class Graph(BaseModel):
    id: uuid.UUID
    name: str
    llm_config: LLMConfig
    created_at: datetime


class ApiKey(BaseModel):
    key: str
    graph_id: uuid.UUID
    created_at: datetime
```

**Step 6: Implementa models/extraction.py**

```python
# mnemosine/models/extraction.py
from __future__ import annotations
from pydantic import BaseModel


class ExtractionEntity(BaseModel):
    id: str
    name: str
    class_: str
    text_span: str
    properties: dict

    model_config = {"populate_by_name": True}

    @classmethod
    def model_validate(cls, obj, **kwargs):
        if isinstance(obj, dict) and "class" in obj:
            obj = dict(obj)
            obj["class_"] = obj.pop("class")
        return super().model_validate(obj, **kwargs)


class ExtractionRelation(BaseModel):
    relation: str
    from_id: str
    to_id: str
    text_span: str | None = None


class ExtractionOutput(BaseModel):
    entities: list[ExtractionEntity]
    relations: list[ExtractionRelation]
```

**Step 7: Implementa models/query.py**

```python
# mnemosine/models/query.py
from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field


class QueryOptions(BaseModel):
    max_hops: int = 2
    top_k: int = 10
    context_budget: int = 4000


class QueryRequest(BaseModel):
    query: str
    strategy: Literal["khop", "hybrid", "pcst"] = "hybrid"
    options: QueryOptions = Field(default_factory=QueryOptions)
    generate: bool = True
    output_format: str = "json"


class QueryResponse(BaseModel):
    answer: str | None = None
    subgraph: str | dict | None = None
    sources: list[str] = []
```

**Step 8: Esegui i test**

```bash
pytest tests/unit/test_models.py -v
```
Expected: 5 PASSED

**Step 9: Commit**

```bash
git add mnemosine/config.py mnemosine/models/ tests/unit/test_models.py
git commit -m "feat: pydantic models and config"
```

---

## Task 3: Database — schema di gestione e connessione

**Files:**
- Create: `mnemosine/db/postgres.py`
- Create: `mnemosine/db/migrations/001_mgmt_schema.sql`
- Test: `tests/unit/test_db_helpers.py` (unit, con mock)

**Step 1: Scrivi il test (unit, con mock asyncpg)**

```python
# tests/unit/test_db_helpers.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from mnemosine.db.postgres import get_pool, execute, fetch_one, fetch_all


@pytest.mark.asyncio
async def test_execute_calls_pool():
    mock_pool = AsyncMock()
    mock_pool.execute = AsyncMock(return_value="UPDATE 1")
    with patch("mnemosine.db.postgres._pool", mock_pool):
        result = await execute("UPDATE foo SET bar=$1", 1)
    mock_pool.execute.assert_called_once_with("UPDATE foo SET bar=$1", 1)


@pytest.mark.asyncio
async def test_fetch_one_returns_record():
    mock_pool = AsyncMock()
    mock_pool.fetchrow = AsyncMock(return_value={"id": 1})
    with patch("mnemosine.db.postgres._pool", mock_pool):
        result = await fetch_one("SELECT * FROM foo WHERE id=$1", 1)
    assert result == {"id": 1}
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_db_helpers.py -v
```
Expected: `ModuleNotFoundError`

**Step 3: Implementa db/postgres.py**

```python
# mnemosine/db/postgres.py
from __future__ import annotations
import asyncpg
from mnemosine.config import settings

_pool: asyncpg.Pool | None = None


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(settings.database_url)
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


async def execute(query: str, *args) -> str:
    pool = await get_pool()
    return await pool.execute(query, *args)


async def fetch_one(query: str, *args) -> asyncpg.Record | None:
    pool = await get_pool()
    return await pool.fetchrow(query, *args)


async def fetch_all(query: str, *args) -> list[asyncpg.Record]:
    pool = await get_pool()
    return await pool.fetch(query, *args)
```

**Step 4: Crea la migration SQL**

```sql
-- mnemosine/db/migrations/001_mgmt_schema.sql

CREATE EXTENSION IF NOT EXISTS vector;
LOAD 'age';
SET search_path = ag_catalog, "$user", public;

CREATE SCHEMA IF NOT EXISTS mnemosine_mgmt;

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.graphs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT NOT NULL,
    llm_config  JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.api_keys (
    key         TEXT PRIMARY KEY,
    graph_id    UUID NOT NULL REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.ontologies (
    graph_id    UUID PRIMARY KEY REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    yaml_content TEXT NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.ingestion_jobs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    graph_id    UUID NOT NULL REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    result      JSONB,
    error       TEXT
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.node_embeddings (
    id          BIGSERIAL PRIMARY KEY,
    graph_id    UUID NOT NULL,
    entity_id   TEXT NOT NULL,
    entity_name TEXT NOT NULL,
    embedding   vector(1536),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (graph_id, entity_id)
);

CREATE INDEX IF NOT EXISTS node_embeddings_hnsw
    ON mnemosine_mgmt.node_embeddings
    USING hnsw (embedding vector_cosine_ops);
```

**Step 5: Esegui i test**

```bash
pytest tests/unit/test_db_helpers.py -v
```
Expected: 2 PASSED

**Step 6: Commit**

```bash
git add mnemosine/db/postgres.py mnemosine/db/migrations/ tests/unit/test_db_helpers.py
git commit -m "feat: db connection pool and management schema migration"
```

---

## Task 4: AGE helper — scrittura e lettura del knowledge graph

**Files:**
- Create: `mnemosine/db/age.py`
- Test: `tests/unit/test_age_helper.py`

**Step 1: Scrivi i test (unit, con mock)**

```python
# tests/unit/test_age_helper.py
import pytest
from unittest.mock import AsyncMock, patch
from mnemosine.db.age import build_merge_entity_query, build_merge_edge_query


def test_build_merge_entity_query():
    query, params = build_merge_entity_query(
        graph_name="graph_abc",
        entity_id="person_mario",
        entity_class="Person",
        properties={"name": "Mario", "age": 30},
    )
    assert "MERGE" in query
    assert "person_mario" in params or any("person_mario" in str(p) for p in params)


def test_build_merge_edge_query():
    query, params = build_merge_edge_query(
        graph_name="graph_abc",
        from_id="person_mario",
        to_id="person_luigi",
        relation="knows",
    )
    assert "MERGE" in query
    assert "knows" in query or "knows" in str(params)
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_age_helper.py -v
```

**Step 3: Implementa db/age.py**

```python
# mnemosine/db/age.py
"""
AGE (Apache Graph Extension) helper.

AGE usa psycopg2 (sincrono) perché il driver asyncpg non supporta
i tipi custom di AGE out-of-the-box. Le scritture avvengono in thread pool.
"""
from __future__ import annotations
import json
import asyncio
from functools import partial
import psycopg2
import psycopg2.extras
from mnemosine.config import settings


def _sync_execute(sql: str, params: tuple = ()) -> list[dict]:
    conn = psycopg2.connect(settings.database_url)
    conn.autocommit = True
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("LOAD 'age'")
            cur.execute("SET search_path = ag_catalog, \"$user\", public")
            cur.execute(sql, params)
            try:
                return [dict(r) for r in cur.fetchall()]
            except psycopg2.ProgrammingError:
                return []
    finally:
        conn.close()


async def age_execute(sql: str, params: tuple = ()) -> list[dict]:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, partial(_sync_execute, sql, params))


async def create_graph(graph_id: str) -> None:
    graph_name = f"graph_{graph_id.replace('-', '_')}"
    await age_execute(f"SELECT create_graph('{graph_name}')")


async def drop_graph(graph_id: str) -> None:
    graph_name = f"graph_{graph_id.replace('-', '_')}"
    await age_execute(f"SELECT drop_graph('{graph_name}', true)")


def build_merge_entity_query(
    graph_name: str,
    entity_id: str,
    entity_class: str,
    properties: dict,
) -> tuple[str, tuple]:
    props_json = json.dumps(properties)
    sql = f"""
        SELECT * FROM cypher('{graph_name}', $$
            MERGE (n:{entity_class} {{id: '{entity_id}'}})
            SET n += {props_json}
            RETURN n
        $$) AS (n agtype)
    """
    return sql, ()


def build_merge_edge_query(
    graph_name: str,
    from_id: str,
    to_id: str,
    relation: str,
) -> tuple[str, tuple]:
    sql = f"""
        SELECT * FROM cypher('{graph_name}', $$
            MATCH (a {{id: '{from_id}'}}), (b {{id: '{to_id}'}})
            MERGE (a)-[:{relation}]->(b)
            RETURN a, b
        $$) AS (a agtype, b agtype)
    """
    return sql, ()


async def merge_entity(graph_id: str, entity_id: str, entity_class: str, properties: dict) -> None:
    graph_name = f"graph_{graph_id.replace('-', '_')}"
    sql, params = build_merge_entity_query(graph_name, entity_id, entity_class, properties)
    await age_execute(sql, params)


async def merge_edge(graph_id: str, from_id: str, to_id: str, relation: str) -> None:
    graph_name = f"graph_{graph_id.replace('-', '_')}"
    sql, params = build_merge_edge_query(graph_name, from_id, to_id, relation)
    await age_execute(sql, params)


async def khop_query(graph_id: str, seed_ids: list[str], max_hops: int) -> list[dict]:
    graph_name = f"graph_{graph_id.replace('-', '_')}"
    seeds_str = ", ".join(f"'{s}'" for s in seed_ids)
    sql = f"""
        SELECT * FROM cypher('{graph_name}', $$
            MATCH (s)-[r*1..{max_hops}]-(n)
            WHERE s.id IN [{seeds_str}]
            RETURN s, r, n
        $$) AS (s agtype, r agtype, n agtype)
    """
    return await age_execute(sql)
```

**Step 4: Esegui i test**

```bash
pytest tests/unit/test_age_helper.py -v
```
Expected: 2 PASSED

**Step 5: Commit**

```bash
git add mnemosine/db/age.py tests/unit/test_age_helper.py
git commit -m "feat: AGE helper for graph operations"
```

---

## Task 5: pgvector helper

**Files:**
- Create: `mnemosine/db/vector.py`
- Test: `tests/unit/test_vector_helper.py`

**Step 1: Scrivi i test**

```python
# tests/unit/test_vector_helper.py
import pytest
from unittest.mock import AsyncMock, patch
from mnemosine.db.vector import build_search_query


def test_build_search_query_returns_sql():
    sql, params = build_search_query(
        graph_id="uuid-123",
        embedding=[0.1, 0.2, 0.3],
        top_k=5,
    )
    assert "node_embeddings" in sql
    assert "uuid-123" in str(params)
    assert 5 in params
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_vector_helper.py -v
```

**Step 3: Implementa db/vector.py**

```python
# mnemosine/db/vector.py
from __future__ import annotations
from mnemosine.db.postgres import fetch_all, execute


def build_search_query(
    graph_id: str,
    embedding: list[float],
    top_k: int,
) -> tuple[str, tuple]:
    vec_str = "[" + ",".join(str(x) for x in embedding) + "]"
    sql = """
        SELECT entity_id, entity_name,
               1 - (embedding <=> $1::vector) AS similarity
        FROM mnemosine_mgmt.node_embeddings
        WHERE graph_id = $2
        ORDER BY embedding <=> $1::vector
        LIMIT $3
    """
    return sql, (vec_str, graph_id, top_k)


async def vector_search(
    graph_id: str,
    embedding: list[float],
    top_k: int,
) -> list[dict]:
    sql, params = build_search_query(graph_id, embedding, top_k)
    rows = await fetch_all(sql, *params)
    return [dict(r) for r in rows]


async def upsert_embedding(
    graph_id: str,
    entity_id: str,
    entity_name: str,
    embedding: list[float],
) -> None:
    vec_str = "[" + ",".join(str(x) for x in embedding) + "]"
    await execute("""
        INSERT INTO mnemosine_mgmt.node_embeddings
            (graph_id, entity_id, entity_name, embedding, updated_at)
        VALUES ($1, $2, $3, $4::vector, now())
        ON CONFLICT (graph_id, entity_id)
        DO UPDATE SET entity_name = EXCLUDED.entity_name,
                      embedding = EXCLUDED.embedding,
                      updated_at = now()
    """, graph_id, entity_id, entity_name, vec_str)
```

**Step 4: Esegui i test**

```bash
pytest tests/unit/test_vector_helper.py -v
```
Expected: 1 PASSED

**Step 5: Commit**

```bash
git add mnemosine/db/vector.py tests/unit/test_vector_helper.py
git commit -m "feat: pgvector upsert and search helper"
```

---

## Task 6: LLM client (LiteLLM wrapper)

**Files:**
- Create: `mnemosine/llm/client.py`
- Test: `tests/unit/test_llm_client.py`

**Step 1: Scrivi i test (con mock LiteLLM)**

```python
# tests/unit/test_llm_client.py
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from mnemosine.llm.client import LLMClient
from mnemosine.models.graph import LLMProviderConfig, LLMConfig


def make_config():
    cfg = LLMProviderConfig(
        provider="openai",
        base_url="https://api.openai.com/v1",
        model="gpt-4o-mini",
        api_key="test-key",
    )
    return LLMConfig(extraction=cfg, embedding=cfg)


@pytest.mark.asyncio
async def test_extract_returns_parsed_output():
    mock_response = MagicMock()
    mock_response.choices[0].message.content = '{"entities": [], "relations": []}'

    with patch("litellm.acompletion", new_callable=AsyncMock, return_value=mock_response):
        client = LLMClient(make_config())
        result = await client.extract(
            text="testo di test",
            ontology_yaml="meta:\n  name: test",
            existing_entities=[],
        )
    assert result.entities == []
    assert result.relations == []


@pytest.mark.asyncio
async def test_embed_returns_float_list():
    mock_response = MagicMock()
    mock_response.data[0].embedding = [0.1, 0.2, 0.3]

    with patch("litellm.aembedding", new_callable=AsyncMock, return_value=mock_response):
        client = LLMClient(make_config())
        result = await client.embed("Mario Rossi")
    assert result == [0.1, 0.2, 0.3]
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_llm_client.py -v
```

**Step 3: Implementa llm/client.py**

```python
# mnemosine/llm/client.py
from __future__ import annotations
import json
import litellm
from mnemosine.models.graph import LLMConfig
from mnemosine.models.extraction import ExtractionOutput

EXTRACTION_SYSTEM_PROMPT = """Sei un sistema di estrazione di informazioni strutturate.
Usa l'ontologia seguente per identificare entità e relazioni nel testo.

<ontology>
{ontology_yaml}
</ontology>

{existing_entities_block}

Restituisci SOLO un oggetto JSON valido con questa struttura:
{{
  "entities": [
    {{"id": "class_slug", "name": "Nome", "class": "ClassName",
      "text_span": "testo originale", "properties": {{}}}}
  ],
  "relations": [
    {{"relation": "relName", "from_id": "id1", "to_id": "id2"}}
  ]
}}
"""


class LLMClient:
    def __init__(self, config: LLMConfig):
        self.config = config

    def _extraction_kwargs(self) -> dict:
        cfg = self.config.extraction
        return {
            "model": cfg.model,
            "api_key": cfg.api_key,
            "api_base": cfg.base_url,
        }

    def _embedding_kwargs(self) -> dict:
        cfg = self.config.embedding
        return {
            "model": cfg.model,
            "api_key": cfg.api_key,
            "api_base": cfg.base_url,
        }

    async def extract(
        self,
        text: str,
        ontology_yaml: str,
        existing_entities: list[dict],
    ) -> ExtractionOutput:
        existing_block = ""
        if existing_entities:
            lines = "\n".join(
                f"- {e['id']} ({e['class_']}) → {e['name']}"
                for e in existing_entities
            )
            existing_block = (
                f"<existing_entities>\n{lines}\n</existing_entities>\n"
                "Riusa questi id se riconosci la stessa entità nel testo."
            )

        system = EXTRACTION_SYSTEM_PROMPT.format(
            ontology_yaml=ontology_yaml,
            existing_entities_block=existing_block,
        )

        for attempt in range(3):
            response = await litellm.acompletion(
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": text},
                ],
                response_format={"type": "json_object"},
                **self._extraction_kwargs(),
            )
            raw = response.choices[0].message.content
            try:
                data = json.loads(raw)
                return ExtractionOutput.model_validate(data)
            except Exception:
                if attempt == 2:
                    return ExtractionOutput(entities=[], relations=[])

    async def embed(self, text: str) -> list[float]:
        response = await litellm.aembedding(
            input=[text],
            **self._embedding_kwargs(),
        )
        return response.data[0].embedding
```

**Step 4: Esegui i test**

```bash
pytest tests/unit/test_llm_client.py -v
```
Expected: 2 PASSED

**Step 5: Commit**

```bash
git add mnemosine/llm/client.py tests/unit/test_llm_client.py
git commit -m "feat: LiteLLM client for extraction and embedding"
```

---

## Task 7: Auth middleware e dependency injection

**Files:**
- Create: `mnemosine/api/deps.py`
- Test: `tests/unit/test_auth.py`

**Step 1: Scrivi i test**

```python
# tests/unit/test_auth.py
import pytest
from unittest.mock import AsyncMock, patch
from fastapi import HTTPException
from mnemosine.api.deps import validate_api_key


@pytest.mark.asyncio
async def test_valid_api_key_returns_graph_id():
    with patch("mnemosine.api.deps.fetch_one", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = {"graph_id": "uuid-123"}
        result = await validate_api_key("valid-key")
    assert result == "uuid-123"


@pytest.mark.asyncio
async def test_invalid_api_key_raises_401():
    with patch("mnemosine.api.deps.fetch_one", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = None
        with pytest.raises(HTTPException) as exc_info:
            await validate_api_key("bad-key")
    assert exc_info.value.status_code == 401
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_auth.py -v
```

**Step 3: Implementa api/deps.py**

```python
# mnemosine/api/deps.py
from __future__ import annotations
from fastapi import Header, HTTPException
from mnemosine.db.postgres import fetch_one


async def validate_api_key(x_api_key: str = Header()) -> str:
    """Dependency: valida l'API key e ritorna il graph_id associato."""
    row = await fetch_one(
        "SELECT graph_id FROM mnemosine_mgmt.api_keys WHERE key = $1",
        x_api_key,
    )
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return str(row["graph_id"])
```

**Step 4: Esegui i test**

```bash
pytest tests/unit/test_auth.py -v
```
Expected: 2 PASSED

**Step 5: Commit**

```bash
git add mnemosine/api/deps.py tests/unit/test_auth.py
git commit -m "feat: API key authentication dependency"
```

---

## Task 8: Ingestion — chunker

**Files:**
- Create: `mnemosine/ingestion/chunker.py`
- Test: `tests/unit/test_chunker.py`

**Step 1: Scrivi i test**

```python
# tests/unit/test_chunker.py
import pytest
from mnemosine.ingestion.chunker import chunk_text, Chunk


def test_short_text_is_single_chunk():
    chunks = chunk_text("Hello world", chunk_size=600, overlap=60)
    assert len(chunks) == 1
    assert chunks[0].text == "Hello world"
    assert chunks[0].offset == 0


def test_long_text_produces_multiple_chunks():
    text = "word " * 300  # ~1500 token
    chunks = chunk_text(text, chunk_size=600, overlap=60)
    assert len(chunks) >= 2


def test_chunks_have_correct_offsets():
    text = "a " * 200
    chunks = chunk_text(text, chunk_size=100, overlap=10)
    assert chunks[0].offset == 0
    assert chunks[1].offset > 0


def test_overlap_is_respected():
    text = "token " * 200
    chunks = chunk_text(text, chunk_size=100, overlap=20)
    # ogni chunk dopo il primo inizia prima della fine del precedente
    for i in range(1, len(chunks)):
        assert chunks[i].offset < chunks[i - 1].offset + (100 * 6)  # ~6 chars per token
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_chunker.py -v
```

**Step 3: Implementa ingestion/chunker.py**

```python
# mnemosine/ingestion/chunker.py
from __future__ import annotations
from dataclasses import dataclass
import tiktoken


@dataclass
class Chunk:
    text: str
    offset: int
    index: int


def chunk_text(
    text: str,
    chunk_size: int = 600,
    overlap: int = 60,
    encoding_name: str = "cl100k_base",
) -> list[Chunk]:
    enc = tiktoken.get_encoding(encoding_name)
    tokens = enc.encode(text)

    if len(tokens) <= chunk_size:
        return [Chunk(text=text, offset=0, index=0)]

    chunks = []
    step = chunk_size - overlap
    idx = 0
    i = 0
    while i < len(tokens):
        chunk_tokens = tokens[i: i + chunk_size]
        chunk_text_str = enc.decode(chunk_tokens)
        # calcola offset approssimativo in caratteri
        prefix_tokens = tokens[:i]
        offset = len(enc.decode(prefix_tokens))
        chunks.append(Chunk(text=chunk_text_str, offset=offset, index=idx))
        i += step
        idx += 1

    return chunks
```

**Step 4: Esegui i test**

```bash
pytest tests/unit/test_chunker.py -v
```
Expected: 4 PASSED

**Step 5: Commit**

```bash
git add mnemosine/ingestion/chunker.py tests/unit/test_chunker.py
git commit -m "feat: text chunker with tiktoken and overlap"
```

---

## Task 9: Ingestion — resolver (entity resolution & merge)

**Files:**
- Create: `mnemosine/ingestion/resolver.py`
- Test: `tests/unit/test_resolver.py`

**Step 1: Scrivi i test**

```python
# tests/unit/test_resolver.py
import pytest
from mnemosine.ingestion.resolver import resolve_entities, merge_properties
from mnemosine.models.extraction import ExtractionEntity, ExtractionOutput, ExtractionRelation


def make_entity(id: str, name: str, class_: str = "Person", props: dict = None) -> ExtractionEntity:
    return ExtractionEntity(id=id, name=name, class_=class_,
                            text_span=name, properties=props or {})


def test_exact_id_match_merges_properties():
    existing = [make_entity("person_mario", "Mario", props={"age": 30})]
    new_entity = make_entity("person_mario", "Mario Rossi", props={"city": "Roma"})
    resolved = resolve_entities([new_entity], existing, similarity_threshold=0.92)
    mario = next(e for e in resolved if e.id == "person_mario")
    assert mario.properties.get("age") == 30
    assert mario.properties.get("city") == "Roma"


def test_no_match_creates_new_entity():
    existing = [make_entity("person_mario", "Mario")]
    new_entity = make_entity("person_luigi", "Luigi")
    resolved = resolve_entities([new_entity], existing, similarity_threshold=0.92)
    assert any(e.id == "person_luigi" for e in resolved)


def test_merge_properties_new_value_overwrites_only_if_not_none():
    base = {"age": 30, "city": None}
    new = {"age": None, "city": "Roma", "job": "Dev"}
    merged = merge_properties(base, new)
    assert merged["age"] == 30        # non sovrascritto (new è None)
    assert merged["city"] == "Roma"   # sovrascritto (base era None)
    assert merged["job"] == "Dev"     # nuovo campo
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_resolver.py -v
```

**Step 3: Implementa ingestion/resolver.py**

```python
# mnemosine/ingestion/resolver.py
"""
Entity resolution: deduplicazione e merge di entità estratte.
Il merge semantico (embedding similarity) è separato e opzionale —
viene fatto solo quando non c'è match su id.
"""
from __future__ import annotations
from mnemosine.models.extraction import ExtractionEntity


def merge_properties(base: dict, new: dict) -> dict:
    result = dict(base)
    for k, v in new.items():
        if v is not None:
            result[k] = v
    return result


def resolve_entities(
    extracted: list[ExtractionEntity],
    existing: list[ExtractionEntity],
    similarity_threshold: float = 0.92,
    embeddings: dict[str, list[float]] | None = None,
) -> list[ExtractionEntity]:
    """
    Risolve le entità estratte contro quelle esistenti.
    - Match esatto su id: merge proprietà.
    - Match semantico (embedding) sopra threshold: merge.
    - Nessun match: entità nuova.

    embeddings: dizionario {entity_id: vector} per il match semantico.
    Se None, il match semantico è saltato.
    """
    existing_by_id: dict[str, ExtractionEntity] = {e.id: e for e in existing}
    resolved: dict[str, ExtractionEntity] = dict(existing_by_id)

    for entity in extracted:
        if entity.id in existing_by_id:
            # match esatto
            merged_props = merge_properties(
                existing_by_id[entity.id].properties,
                entity.properties,
            )
            resolved[entity.id] = existing_by_id[entity.id].model_copy(
                update={"properties": merged_props}
            )
        elif embeddings and entity.id in embeddings:
            # tenta match semantico
            best_id = _find_semantic_match(
                embeddings[entity.id],
                {k: embeddings[k] for k in existing_by_id if k in embeddings},
                similarity_threshold,
            )
            if best_id:
                merged_props = merge_properties(
                    existing_by_id[best_id].properties,
                    entity.properties,
                )
                resolved[best_id] = existing_by_id[best_id].model_copy(
                    update={"properties": merged_props}
                )
            else:
                resolved[entity.id] = entity
        else:
            resolved[entity.id] = entity

    return list(resolved.values())


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x ** 2 for x in a) ** 0.5
    norm_b = sum(x ** 2 for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _find_semantic_match(
    query_vec: list[float],
    candidate_vecs: dict[str, list[float]],
    threshold: float,
) -> str | None:
    best_id, best_score = None, 0.0
    for eid, vec in candidate_vecs.items():
        score = _cosine_similarity(query_vec, vec)
        if score > best_score:
            best_score, best_id = score, eid
    return best_id if best_score >= threshold else None
```

**Step 4: Esegui i test**

```bash
pytest tests/unit/test_resolver.py -v
```
Expected: 3 PASSED

**Step 5: Commit**

```bash
git add mnemosine/ingestion/resolver.py tests/unit/test_resolver.py
git commit -m "feat: entity resolution with exact id match and semantic merge"
```

---

## Task 10: Ingestion — writer e Celery pipeline

**Files:**
- Create: `mnemosine/ingestion/writer.py`
- Create: `mnemosine/ingestion/pipeline.py`
- Test: `tests/unit/test_ingestion_pipeline.py`

**Step 1: Scrivi i test (mock di tutti gli I/O)**

```python
# tests/unit/test_ingestion_pipeline.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from mnemosine.ingestion.pipeline import run_ingestion


@pytest.mark.asyncio
async def test_run_ingestion_calls_writer_for_each_entity():
    mock_ontology_row = {"yaml_content": """
meta:
  name: t
  description: d
  version: "1.0.0"
  language: en
classes:
  Person:
    description: p
    properties:
      - {name: id, type: string, required: true}
      - {name: name, type: string, required: true}
relations: {}
"""}
    with (
        patch("mnemosine.ingestion.pipeline.fetch_one",
              new_callable=AsyncMock, return_value=mock_ontology_row),
        patch("mnemosine.ingestion.pipeline.fetch_all",
              new_callable=AsyncMock, return_value=[]),
        patch("mnemosine.ingestion.pipeline.LLMClient") as mock_llm_cls,
        patch("mnemosine.ingestion.pipeline.vector_search",
              new_callable=AsyncMock, return_value=[]),
        patch("mnemosine.ingestion.pipeline.merge_entity",
              new_callable=AsyncMock) as mock_merge,
        patch("mnemosine.ingestion.pipeline.merge_edge",
              new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.upsert_embedding",
              new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.execute",
              new_callable=AsyncMock),
    ):
        from mnemosine.models.extraction import ExtractionOutput, ExtractionEntity
        mock_llm = AsyncMock()
        mock_llm.extract.return_value = ExtractionOutput(
            entities=[ExtractionEntity(id="person_mario", name="Mario",
                                       class_="Person", text_span="Mario",
                                       properties={})],
            relations=[],
        )
        mock_llm.embed.return_value = [0.1] * 1536
        mock_llm_cls.return_value = mock_llm

        result = await run_ingestion(
            graph_id="test-uuid",
            text="Mario è una persona.",
            llm_config_dict={
                "extraction": {"provider": "openai", "base_url": "http://x",
                               "model": "gpt-4o-mini", "api_key": "k"},
                "embedding": {"provider": "openai", "base_url": "http://x",
                              "model": "text-embedding-3-small", "api_key": "k"},
            },
        )

    mock_merge.assert_called_once()
    assert result["entities_created"] == 1
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_ingestion_pipeline.py -v
```

**Step 3: Implementa ingestion/writer.py**

```python
# mnemosine/ingestion/writer.py
from __future__ import annotations
from mnemosine.db.age import merge_entity, merge_edge
from mnemosine.db.vector import upsert_embedding
from mnemosine.models.extraction import ExtractionOutput


async def write_extraction(
    graph_id: str,
    output: ExtractionOutput,
    embeddings: dict[str, list[float]],
) -> dict:
    created_entities = 0
    created_relations = 0

    for entity in output.entities:
        props = {"id": entity.id, "name": entity.name, **entity.properties}
        await merge_entity(graph_id, entity.id, entity.class_, props)
        created_entities += 1

        if entity.id in embeddings:
            await upsert_embedding(
                graph_id, entity.id, entity.name, embeddings[entity.id]
            )

    for relation in output.relations:
        await merge_edge(graph_id, relation.from_id, relation.to_id, relation.relation)
        created_relations += 1

    return {"entities_created": created_entities, "relations_created": created_relations}
```

**Step 4: Implementa ingestion/pipeline.py**

```python
# mnemosine/ingestion/pipeline.py
from __future__ import annotations
import asyncio
from celery import Celery
from mnemosine.config import settings
from mnemosine.db.postgres import fetch_one, fetch_all, execute
from mnemosine.db.vector import vector_search, upsert_embedding
from mnemosine.db.age import merge_entity, merge_edge
from mnemosine.ingestion.chunker import chunk_text
from mnemosine.ingestion.resolver import resolve_entities
from mnemosine.ingestion.writer import write_extraction
from mnemosine.llm.client import LLMClient
from mnemosine.models.graph import LLMConfig
from mnemosine.models.extraction import ExtractionEntity

celery_app = Celery("mnemosine", broker=settings.redis_url, backend=settings.redis_url)


async def run_ingestion(graph_id: str, text: str, llm_config_dict: dict) -> dict:
    llm_config = LLMConfig.model_validate(llm_config_dict)
    client = LLMClient(llm_config)

    ontology_row = await fetch_one(
        "SELECT yaml_content FROM mnemosine_mgmt.ontologies WHERE graph_id = $1",
        graph_id,
    )
    if ontology_row is None:
        raise ValueError(f"No ontology found for graph {graph_id}")
    ontology_yaml = ontology_row["yaml_content"]

    chunks = chunk_text(text)
    total_entities_created = 0
    total_relations_created = 0

    for chunk in chunks:
        # Step 7: entity seeding — carica entità esistenti vicine al chunk
        chunk_embedding = await client.embed(chunk.text)
        nearby = await vector_search(graph_id, chunk_embedding, top_k=20)
        existing_entities = [
            ExtractionEntity(id=r["entity_id"], name=r["entity_name"],
                             class_="", text_span="", properties={})
            for r in nearby
        ]

        # Step 8: extraction
        extracted = await client.extract(
            text=chunk.text,
            ontology_yaml=ontology_yaml,
            existing_entities=[e.model_dump() for e in existing_entities],
        )

        # Step 10: resolution & merge
        resolved_entities = resolve_entities(extracted.entities, existing_entities)
        from mnemosine.models.extraction import ExtractionOutput
        resolved_output = ExtractionOutput(
            entities=resolved_entities,
            relations=extracted.relations,
        )

        # Step 12: embed new/updated entities
        embeddings: dict[str, list[float]] = {}
        for entity in resolved_output.entities:
            embed_text = f"{entity.name} {' '.join(str(v) for v in entity.properties.values())}"
            embeddings[entity.id] = await client.embed(embed_text)

        # Step 11-12: write
        stats = await write_extraction(graph_id, resolved_output, embeddings)
        total_entities_created += stats["entities_created"]
        total_relations_created += stats["relations_created"]

    return {
        "entities_created": total_entities_created,
        "relations_created": total_relations_created,
    }


@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)
def ingest_task(self, graph_id: str, text: str, llm_config_dict: dict, job_id: str):
    import asyncio

    async def _run():
        try:
            await execute(
                "UPDATE mnemosine_mgmt.ingestion_jobs SET status='running' WHERE id=$1",
                job_id,
            )
            result = await run_ingestion(graph_id, text, llm_config_dict)
            await execute(
                """UPDATE mnemosine_mgmt.ingestion_jobs
                   SET status='completed', completed_at=now(), result=$1
                   WHERE id=$2""",
                result, job_id,
            )
        except Exception as exc:
            await execute(
                """UPDATE mnemosine_mgmt.ingestion_jobs
                   SET status='failed', completed_at=now(), error=$1
                   WHERE id=$2""",
                str(exc), job_id,
            )
            raise self.retry(exc=exc)

    asyncio.run(_run())
```

**Step 5: Esegui i test**

```bash
pytest tests/unit/test_ingestion_pipeline.py -v
```
Expected: 1 PASSED

**Step 6: Commit**

```bash
git add mnemosine/ingestion/ tests/unit/test_ingestion_pipeline.py
git commit -m "feat: ingestion pipeline with Celery task"
```

---

## Task 11: Formatter registry e formatter built-in

**Files:**
- Create: `mnemosine/retrieval/formatters/registry.py`
- Create: `mnemosine/retrieval/formatters/base.py`
- Create: `mnemosine/retrieval/formatters/json_fmt.py`
- Create: `mnemosine/retrieval/formatters/dot_fmt.py`
- Create: `mnemosine/retrieval/formatters/text_fmt.py`
- Create: `mnemosine/retrieval/formatters/markdown_fmt.py`
- Test: `tests/unit/test_formatters.py`

**Step 1: Scrivi i test**

```python
# tests/unit/test_formatters.py
import pytest
from mnemosine.retrieval.formatters.registry import formatter_registry
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity, SubgraphRelation


def make_subgraph():
    return Subgraph(
        entities=[
            SubgraphEntity(id="person_mario", name="Mario", class_="Person", properties={}),
            SubgraphEntity(id="person_luigi", name="Luigi", class_="Person", properties={}),
        ],
        relations=[
            SubgraphRelation(relation="knows", from_id="person_mario", to_id="person_luigi"),
        ],
    )


def test_json_formatter_returns_dict():
    result = formatter_registry.format("json", make_subgraph())
    assert isinstance(result, dict)
    assert "entities" in result
    assert "relations" in result


def test_dot_formatter_returns_digraph():
    result = formatter_registry.format("dot", make_subgraph())
    assert "digraph" in result
    assert "Mario" in result
    assert "Luigi" in result
    assert "knows" in result


def test_text_formatter_returns_triples():
    result = formatter_registry.format("text", make_subgraph())
    assert "Mario" in result
    assert "knows" in result
    assert "Luigi" in result


def test_markdown_formatter_returns_tables():
    result = formatter_registry.format("markdown", make_subgraph())
    assert "##" in result or "|" in result


def test_unknown_format_raises():
    with pytest.raises(ValueError, match="unknown_fmt"):
        formatter_registry.format("unknown_fmt", make_subgraph())


def test_list_formats_includes_builtins():
    formats = formatter_registry.list_formats()
    assert set(["json", "dot", "text", "markdown"]).issubset(set(formats))
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_formatters.py -v
```

**Step 3: Implementa base.py e registry**

```python
# mnemosine/retrieval/formatters/base.py
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class SubgraphEntity:
    id: str
    name: str
    class_: str
    properties: dict


@dataclass
class SubgraphRelation:
    relation: str
    from_id: str
    to_id: str


@dataclass
class Subgraph:
    entities: list[SubgraphEntity] = field(default_factory=list)
    relations: list[SubgraphRelation] = field(default_factory=list)


class SubgraphFormatter(ABC):
    @abstractmethod
    def format(self, subgraph: Subgraph) -> str | dict:
        ...
```

```python
# mnemosine/retrieval/formatters/registry.py
from __future__ import annotations
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphFormatter


class FormatterRegistry:
    def __init__(self):
        self._formatters: dict[str, SubgraphFormatter] = {}

    def register(self, name: str):
        def decorator(cls):
            self._formatters[name] = cls()
            return cls
        return decorator

    def format(self, name: str, subgraph: Subgraph) -> str | dict:
        if name not in self._formatters:
            raise ValueError(f"Unknown formatter: {name}")
        return self._formatters[name].format(subgraph)

    def list_formats(self) -> list[str]:
        return list(self._formatters.keys())


formatter_registry = FormatterRegistry()

# auto-import built-ins to trigger registration
from mnemosine.retrieval.formatters import json_fmt, dot_fmt, text_fmt, markdown_fmt  # noqa
```

**Step 4: Implementa i quattro formatter**

```python
# mnemosine/retrieval/formatters/json_fmt.py
from mnemosine.retrieval.formatters.registry import formatter_registry
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphFormatter


@formatter_registry.register("json")
class JsonFormatter(SubgraphFormatter):
    def format(self, subgraph: Subgraph) -> dict:
        return {
            "entities": [
                {"id": e.id, "name": e.name, "class": e.class_, "properties": e.properties}
                for e in subgraph.entities
            ],
            "relations": [
                {"relation": r.relation, "from_id": r.from_id, "to_id": r.to_id}
                for r in subgraph.relations
            ],
        }
```

```python
# mnemosine/retrieval/formatters/dot_fmt.py
from mnemosine.retrieval.formatters.registry import formatter_registry
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphFormatter


@formatter_registry.register("dot")
class DotFormatter(SubgraphFormatter):
    def format(self, subgraph: Subgraph) -> str:
        lines = ["digraph mnemosine {", '  rankdir=LR;']
        for e in subgraph.entities:
            label = e.name.replace('"', '\\"')
            lines.append(f'  "{e.id}" [label="{label} ({e.class_})"];')
        for r in subgraph.relations:
            lines.append(f'  "{r.from_id}" -> "{r.to_id}" [label="{r.relation}"];')
        lines.append("}")
        return "\n".join(lines)
```

```python
# mnemosine/retrieval/formatters/text_fmt.py
from mnemosine.retrieval.formatters.registry import formatter_registry
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphFormatter


@formatter_registry.register("text")
class TextFormatter(SubgraphFormatter):
    def format(self, subgraph: Subgraph) -> str:
        id_to_name = {e.id: e.name for e in subgraph.entities}
        lines = ["Entities:"]
        for e in subgraph.entities:
            lines.append(f"  - {e.name} ({e.class_})")
        lines.append("\nRelations:")
        for r in subgraph.relations:
            src = id_to_name.get(r.from_id, r.from_id)
            dst = id_to_name.get(r.to_id, r.to_id)
            lines.append(f"  - {src} --[{r.relation}]--> {dst}")
        return "\n".join(lines)
```

```python
# mnemosine/retrieval/formatters/markdown_fmt.py
from mnemosine.retrieval.formatters.registry import formatter_registry
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphFormatter


@formatter_registry.register("markdown")
class MarkdownFormatter(SubgraphFormatter):
    def format(self, subgraph: Subgraph) -> str:
        lines = ["## Entities", "| ID | Name | Class |", "|---|---|---|"]
        for e in subgraph.entities:
            lines.append(f"| {e.id} | {e.name} | {e.class_} |")
        lines += ["", "## Relations", "| From | Relation | To |", "|---|---|---|"]
        for r in subgraph.relations:
            lines.append(f"| {r.from_id} | {r.relation} | {r.to_id} |")
        return "\n".join(lines)
```

**Step 5: Esegui i test**

```bash
pytest tests/unit/test_formatters.py -v
```
Expected: 6 PASSED

**Step 6: Commit**

```bash
git add mnemosine/retrieval/formatters/ tests/unit/test_formatters.py
git commit -m "feat: formatter registry with json/dot/text/markdown built-ins"
```

---

## Task 12: Retrieval strategies

**Files:**
- Create: `mnemosine/retrieval/strategies/base.py`
- Create: `mnemosine/retrieval/strategies/khop.py`
- Create: `mnemosine/retrieval/strategies/hybrid.py`
- Create: `mnemosine/retrieval/strategies/pcst.py`
- Create: `mnemosine/retrieval/seeder.py`
- Test: `tests/unit/test_strategies.py`

**Step 1: Scrivi i test**

```python
# tests/unit/test_strategies.py
import pytest
from unittest.mock import AsyncMock, patch
from mnemosine.retrieval.strategies.khop import KHopStrategy
from mnemosine.retrieval.strategies.hybrid import HybridStrategy
from mnemosine.retrieval.strategies.pcst import PCSTStrategy
from mnemosine.retrieval.formatters.base import SubgraphEntity, SubgraphRelation


SEED_ENTITIES = [
    SubgraphEntity(id="person_mario", name="Mario", class_="Person", properties={}),
]


@pytest.mark.asyncio
async def test_khop_strategy_returns_subgraph():
    mock_rows = [
        {"s": '{"id": "person_mario"}', "r": '[{"type": "knows"}]',
         "n": '{"id": "person_luigi", "name": "Luigi"}'},
    ]
    with patch("mnemosine.retrieval.strategies.khop.age_execute",
               new_callable=AsyncMock, return_value=mock_rows):
        strategy = KHopStrategy()
        subgraph = await strategy.retrieve(
            graph_id="test-uuid",
            seed_entities=SEED_ENTITIES,
            max_hops=2,
            query_embedding=[0.1] * 10,
        )
    assert subgraph is not None


@pytest.mark.asyncio
async def test_pcst_strategy_returns_connected_subgraph():
    with patch("mnemosine.retrieval.strategies.pcst.age_execute",
               new_callable=AsyncMock, return_value=[]):
        with patch("mnemosine.retrieval.strategies.pcst.vector_search",
                   new_callable=AsyncMock, return_value=[]):
            strategy = PCSTStrategy()
            subgraph = await strategy.retrieve(
                graph_id="test-uuid",
                seed_entities=SEED_ENTITIES,
                max_hops=2,
                query_embedding=[0.1] * 10,
                max_nodes=50,
            )
    assert subgraph is not None
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_strategies.py -v
```

**Step 3: Implementa strategies/base.py**

```python
# mnemosine/retrieval/strategies/base.py
from __future__ import annotations
from abc import ABC, abstractmethod
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity


class RetrievalStrategy(ABC):
    @abstractmethod
    async def retrieve(
        self,
        graph_id: str,
        seed_entities: list[SubgraphEntity],
        max_hops: int,
        query_embedding: list[float],
        **kwargs,
    ) -> Subgraph:
        ...
```

**Step 4: Implementa khop.py**

```python
# mnemosine/retrieval/strategies/khop.py
from __future__ import annotations
import json
from mnemosine.db.age import age_execute
from mnemosine.retrieval.strategies.base import RetrievalStrategy
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity, SubgraphRelation


class KHopStrategy(RetrievalStrategy):
    async def retrieve(
        self,
        graph_id: str,
        seed_entities: list[SubgraphEntity],
        max_hops: int = 2,
        query_embedding: list[float] = None,
        **kwargs,
    ) -> Subgraph:
        graph_name = f"graph_{graph_id.replace('-', '_')}"
        seed_ids = [e.id for e in seed_entities]
        seeds_str = ", ".join(f"'{s}'" for s in seed_ids)

        sql = f"""
            SELECT * FROM cypher('{graph_name}', $$
                MATCH (s)-[r*1..{max_hops}]-(n)
                WHERE s.id IN [{seeds_str}]
                RETURN s, r, n
            $$) AS (s agtype, r agtype, n agtype)
        """
        rows = await age_execute(sql)
        return _parse_age_rows(rows, seed_entities)


def _parse_age_rows(rows: list[dict], seeds: list[SubgraphEntity]) -> Subgraph:
    entities: dict[str, SubgraphEntity] = {e.id: e for e in seeds}
    relations: list[SubgraphRelation] = []

    for row in rows:
        try:
            n_data = json.loads(str(row.get("n", "{}")))
            if "id" in n_data:
                eid = n_data["id"]
                if eid not in entities:
                    entities[eid] = SubgraphEntity(
                        id=eid,
                        name=n_data.get("name", eid),
                        class_=n_data.get("label", ""),
                        properties={k: v for k, v in n_data.items()
                                    if k not in ("id", "name", "label")},
                    )
        except (json.JSONDecodeError, TypeError):
            pass

    return Subgraph(entities=list(entities.values()), relations=relations)
```

**Step 5: Implementa hybrid.py**

```python
# mnemosine/retrieval/strategies/hybrid.py
from __future__ import annotations
from mnemosine.retrieval.strategies.khop import KHopStrategy
from mnemosine.retrieval.strategies.base import RetrievalStrategy
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity
from mnemosine.db.vector import vector_search


class HybridStrategy(RetrievalStrategy):
    def __init__(self, alpha: float = 0.5):
        self.alpha = alpha
        self._khop = KHopStrategy()

    async def retrieve(
        self,
        graph_id: str,
        seed_entities: list[SubgraphEntity],
        max_hops: int = 2,
        query_embedding: list[float] = None,
        top_k: int = 10,
        **kwargs,
    ) -> Subgraph:
        # pass 1: strutturale
        khop_subgraph = await self._khop.retrieve(
            graph_id, seed_entities, max_hops, query_embedding
        )

        # pass 2: semantico — vector search nel neighborhood
        if query_embedding:
            nearby = await vector_search(graph_id, query_embedding, top_k=top_k)
            vector_ids = {r["entity_id"] for r in nearby}

            # rerank: entità nel subgraph ordinate per score ibrido
            entity_map = {e.id: e for e in khop_subgraph.entities}
            for r in nearby:
                if r["entity_id"] not in entity_map:
                    entity_map[r["entity_id"]] = SubgraphEntity(
                        id=r["entity_id"],
                        name=r["entity_name"],
                        class_="",
                        properties={},
                    )

            return Subgraph(
                entities=list(entity_map.values()),
                relations=khop_subgraph.relations,
            )

        return khop_subgraph
```

**Step 6: Implementa pcst.py**

```python
# mnemosine/retrieval/strategies/pcst.py
"""
Prize-Collecting Steiner Tree retrieval.
Usa pcst_fast per trovare il subgraph connesso che massimizza (prize - cost).
"""
from __future__ import annotations
import numpy as np
from pcst_fast import pcst_fast
from mnemosine.db.age import age_execute
from mnemosine.db.vector import vector_search
from mnemosine.retrieval.strategies.base import RetrievalStrategy
from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity, SubgraphRelation


class PCSTStrategy(RetrievalStrategy):
    async def retrieve(
        self,
        graph_id: str,
        seed_entities: list[SubgraphEntity],
        max_hops: int = 3,
        query_embedding: list[float] = None,
        max_nodes: int = 50,
        **kwargs,
    ) -> Subgraph:
        graph_name = f"graph_{graph_id.replace('-', '_')}"
        seed_ids = [e.id for e in seed_entities]
        seeds_str = ", ".join(f"'{s}'" for s in seed_ids)

        # recupera neighbourhood esteso
        sql = f"""
            SELECT * FROM cypher('{graph_name}', $$
                MATCH (s)-[r*1..{max_hops}]-(n)
                WHERE s.id IN [{seeds_str}]
                RETURN s.id, type(r[0]), n.id, n.name
            $$) AS (src_id agtype, rel_type agtype, dst_id agtype, dst_name agtype)
        """
        rows = await age_execute(sql)

        if not rows:
            return Subgraph(entities=list(seed_entities), relations=[])

        # recupera similarità vettoriale per i nodi
        similarities: dict[str, float] = {}
        if query_embedding:
            nearby = await vector_search(graph_id, query_embedding, top_k=max_nodes)
            similarities = {r["entity_id"]: float(r["similarity"]) for r in nearby}

        # costruisci grafo per PCST
        node_ids: list[str] = list({
            str(r.get("src_id", "")).strip('"')
            for r in rows
        } | {
            str(r.get("dst_id", "")).strip('"')
            for r in rows
        })
        node_index = {nid: i for i, nid in enumerate(node_ids)}

        prizes = np.array([
            similarities.get(nid, 0.0)
            for nid in node_ids
        ], dtype=float)

        edges = []
        costs = []
        for r in rows:
            src = str(r.get("src_id", "")).strip('"')
            dst = str(r.get("dst_id", "")).strip('"')
            if src in node_index and dst in node_index:
                edges.append((node_index[src], node_index[dst]))
                costs.append(0.1)  # costo uniforme

        if not edges:
            return Subgraph(entities=list(seed_entities), relations=[])

        edges_arr = np.array(edges, dtype=np.int64)
        costs_arr = np.array(costs, dtype=float)

        root = node_index.get(seed_ids[0], -1)
        selected_nodes, selected_edges = pcst_fast(
            edges_arr, prizes, costs_arr,
            root=root, num_clusters=1, pruning="gw", verbosity_level=0,
        )

        result_entities = [
            SubgraphEntity(id=node_ids[i], name=node_ids[i], class_="", properties={})
            for i in selected_nodes
        ]
        result_relations = [
            SubgraphRelation(
                relation="related",
                from_id=node_ids[edges[i][0]],
                to_id=node_ids[edges[i][1]],
            )
            for i in selected_edges
        ]

        return Subgraph(entities=result_entities, relations=result_relations)
```

**Step 7: Implementa retrieval/seeder.py**

```python
# mnemosine/retrieval/seeder.py
from __future__ import annotations
from mnemosine.db.vector import vector_search
from mnemosine.retrieval.formatters.base import SubgraphEntity


async def get_seed_entities(
    graph_id: str,
    query_embedding: list[float],
    top_k: int = 10,
) -> list[SubgraphEntity]:
    rows = await vector_search(graph_id, query_embedding, top_k=top_k)
    return [
        SubgraphEntity(
            id=r["entity_id"],
            name=r["entity_name"],
            class_="",
            properties={},
        )
        for r in rows
    ]
```

**Step 8: Esegui i test**

```bash
pytest tests/unit/test_strategies.py -v
```
Expected: 2 PASSED

**Step 9: Commit**

```bash
git add mnemosine/retrieval/ tests/unit/test_strategies.py
git commit -m "feat: retrieval strategies (khop, hybrid, PCST) and seeder"
```

---

## Task 13: Retrieval pipeline

**Files:**
- Create: `mnemosine/retrieval/pipeline.py`
- Test: `tests/unit/test_retrieval_pipeline.py`

**Step 1: Scrivi i test**

```python
# tests/unit/test_retrieval_pipeline.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from mnemosine.retrieval.pipeline import run_retrieval
from mnemosine.models.query import QueryRequest, QueryOptions


@pytest.mark.asyncio
async def test_run_retrieval_returns_answer_when_generate_true():
    from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity

    mock_subgraph = Subgraph(
        entities=[SubgraphEntity(id="e1", name="Mario", class_="Person", properties={})],
        relations=[],
    )

    with (
        patch("mnemosine.retrieval.pipeline.LLMClient") as mock_llm_cls,
        patch("mnemosine.retrieval.pipeline.get_seed_entities",
              new_callable=AsyncMock,
              return_value=mock_subgraph.entities),
        patch("mnemosine.retrieval.pipeline.HybridStrategy") as mock_strat_cls,
        patch("mnemosine.retrieval.pipeline.fetch_one",
              new_callable=AsyncMock,
              return_value={"yaml_content": "meta:\n  name: t\n  description: d\n  version: '1.0.0'\n  language: en\nclasses: {}\nrelations: {}",
                            "llm_config": {}}),
    ):
        mock_strat = AsyncMock()
        mock_strat.retrieve = AsyncMock(return_value=mock_subgraph)
        mock_strat_cls.return_value = mock_strat

        mock_llm = AsyncMock()
        mock_llm.embed.return_value = [0.1] * 10
        mock_llm_cls.return_value = mock_llm

        with patch("litellm.acompletion", new_callable=AsyncMock) as mock_completion:
            mock_response = MagicMock()
            mock_response.choices[0].message.content = "Mario è una persona."
            mock_completion.return_value = mock_response

            req = QueryRequest(query="chi è Mario?", strategy="hybrid")
            response = await run_retrieval(
                graph_id="test-uuid",
                request=req,
                llm_config_dict={
                    "extraction": {"provider": "openai", "base_url": "http://x",
                                   "model": "gpt-4o-mini", "api_key": "k"},
                    "embedding": {"provider": "openai", "base_url": "http://x",
                                  "model": "text-embedding-3-small", "api_key": "k"},
                },
            )

    assert response.subgraph is not None
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_retrieval_pipeline.py -v
```

**Step 3: Implementa retrieval/pipeline.py**

```python
# mnemosine/retrieval/pipeline.py
from __future__ import annotations
import litellm
from mnemosine.db.postgres import fetch_one
from mnemosine.llm.client import LLMClient
from mnemosine.models.graph import LLMConfig
from mnemosine.models.query import QueryRequest, QueryResponse
from mnemosine.retrieval.seeder import get_seed_entities
from mnemosine.retrieval.strategies.khop import KHopStrategy
from mnemosine.retrieval.strategies.hybrid import HybridStrategy
from mnemosine.retrieval.strategies.pcst import PCSTStrategy
from mnemosine.retrieval.formatters.registry import formatter_registry
from mnemosine.retrieval.formatters.base import Subgraph

STRATEGIES = {
    "khop": KHopStrategy,
    "hybrid": HybridStrategy,
    "pcst": PCSTStrategy,
}


async def run_retrieval(
    graph_id: str,
    request: QueryRequest,
    llm_config_dict: dict,
) -> QueryResponse:
    llm_config = LLMConfig.model_validate(llm_config_dict)
    client = LLMClient(llm_config)

    # 1. embed query
    query_embedding = await client.embed(request.query)

    # 2. seed entities
    seeds = await get_seed_entities(graph_id, query_embedding, top_k=request.options.top_k)

    # 3. strategy
    strategy_cls = STRATEGIES.get(request.strategy, HybridStrategy)
    strategy = strategy_cls()
    subgraph: Subgraph = await strategy.retrieve(
        graph_id=graph_id,
        seed_entities=seeds,
        max_hops=request.options.max_hops,
        query_embedding=query_embedding,
        top_k=request.options.top_k,
    )

    # 4. format subgraph
    formatted = formatter_registry.format(request.output_format, subgraph)

    # 5. generate answer
    answer = None
    if request.generate:
        subgraph_text = formatted if isinstance(formatted, str) else str(formatted)
        generation_prompt = (
            f"Usa il seguente knowledge graph per rispondere alla domanda.\n\n"
            f"Knowledge graph:\n{subgraph_text}\n\n"
            f"Domanda: {request.query}"
        )
        response = await litellm.acompletion(
            model=llm_config.extraction.model,
            api_key=llm_config.extraction.api_key,
            api_base=llm_config.extraction.base_url,
            messages=[{"role": "user", "content": generation_prompt}],
        )
        answer = response.choices[0].message.content

    sources = [e.id for e in subgraph.entities]

    return QueryResponse(answer=answer, subgraph=formatted, sources=sources)
```

**Step 4: Esegui i test**

```bash
pytest tests/unit/test_retrieval_pipeline.py -v
```
Expected: 1 PASSED

**Step 5: Commit**

```bash
git add mnemosine/retrieval/pipeline.py tests/unit/test_retrieval_pipeline.py
git commit -m "feat: retrieval pipeline with strategy routing and generation"
```

---

## Task 14: API routers e FastAPI app

**Files:**
- Create: `mnemosine/api/routers/graphs.py`
- Create: `mnemosine/api/routers/ontology.py`
- Create: `mnemosine/api/routers/ingest.py`
- Create: `mnemosine/api/routers/query.py`
- Create: `mnemosine/api/main.py`
- Test: `tests/unit/test_api_routers.py`

**Step 1: Scrivi i test (con TestClient)**

```python
# tests/unit/test_api_routers.py
import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from mnemosine.api.main import app


client = TestClient(app)


def test_health_returns_200():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ingest_without_api_key_returns_401():
    response = client.post("/graphs/test-uuid/ingest", json={"text": "hello"})
    assert response.status_code == 422 or response.status_code == 401


def test_query_formats_returns_list():
    with patch("mnemosine.api.deps.fetch_one",
               new_callable=AsyncMock,
               return_value={"graph_id": "test-uuid"}):
        response = client.get(
            "/graphs/test-uuid/query/formats",
            headers={"X-API-Key": "test-key"},
        )
    assert response.status_code == 200
    data = response.json()
    assert "formats" in data
    assert "json" in data["formats"]
```

**Step 2: Verifica fallimento**

```bash
pytest tests/unit/test_api_routers.py -v
```

**Step 3: Implementa api/routers/graphs.py**

```python
# mnemosine/api/routers/graphs.py
from __future__ import annotations
import uuid
import secrets
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from mnemosine.api.deps import validate_api_key
from mnemosine.db.postgres import fetch_one, fetch_all, execute
from mnemosine.db.age import create_graph, drop_graph

router = APIRouter(prefix="/graphs", tags=["graphs"])


class CreateGraphRequest(BaseModel):
    name: str
    llm_config: dict


@router.post("", status_code=201)
async def create_graph_endpoint(body: CreateGraphRequest):
    graph_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.graphs (id, name, llm_config) VALUES ($1, $2, $3)",
        graph_id, body.name, body.llm_config,
    )
    await create_graph(graph_id)
    api_key = secrets.token_urlsafe(32)
    await execute(
        "INSERT INTO mnemosine_mgmt.api_keys (key, graph_id) VALUES ($1, $2)",
        api_key, graph_id,
    )
    return {"graph_id": graph_id, "api_key": api_key}


@router.get("/{graph_id}")
async def get_graph(graph_id: str, _gid: str = Depends(validate_api_key)):
    row = await fetch_one(
        "SELECT id, name, created_at FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if row is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Graph not found")
    return dict(row)


@router.delete("/{graph_id}", status_code=204)
async def delete_graph(graph_id: str, _gid: str = Depends(validate_api_key)):
    await drop_graph(graph_id)
    await execute("DELETE FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id)


@router.post("/{graph_id}/api-keys", status_code=201)
async def create_api_key(graph_id: str, _gid: str = Depends(validate_api_key)):
    key = secrets.token_urlsafe(32)
    await execute(
        "INSERT INTO mnemosine_mgmt.api_keys (key, graph_id) VALUES ($1, $2)",
        key, graph_id,
    )
    return {"key": key}


@router.delete("/{graph_id}/api-keys/{key}", status_code=204)
async def revoke_api_key(graph_id: str, key: str, _gid: str = Depends(validate_api_key)):
    await execute(
        "DELETE FROM mnemosine_mgmt.api_keys WHERE key=$1 AND graph_id=$2",
        key, graph_id,
    )
```

**Step 4: Implementa api/routers/ontology.py**

```python
# mnemosine/api/routers/ontology.py
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from mnemosine.api.deps import validate_api_key
from mnemosine.db.postgres import fetch_one, execute
from mnemosine.models.ontology import Ontology

router = APIRouter(prefix="/graphs", tags=["ontology"])


class OntologyUploadRequest(BaseModel):
    yaml_content: str


@router.put("/{graph_id}/ontology")
async def upload_ontology(
    graph_id: str,
    body: OntologyUploadRequest,
    _gid: str = Depends(validate_api_key),
):
    # validate
    try:
        Ontology.from_yaml(body.yaml_content)
    except Exception as e:
        raise HTTPException(status_code=422, detail=str(e))

    await execute(
        """INSERT INTO mnemosine_mgmt.ontologies (graph_id, yaml_content, updated_at)
           VALUES ($1, $2, now())
           ON CONFLICT (graph_id) DO UPDATE
           SET yaml_content = EXCLUDED.yaml_content, updated_at = now()""",
        graph_id, body.yaml_content,
    )
    return {"status": "ok"}


@router.get("/{graph_id}/ontology")
async def get_ontology(graph_id: str, _gid: str = Depends(validate_api_key)):
    row = await fetch_one(
        "SELECT yaml_content, updated_at FROM mnemosine_mgmt.ontologies WHERE graph_id=$1",
        graph_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="No ontology found")
    return dict(row)
```

**Step 5: Implementa api/routers/ingest.py**

```python
# mnemosine/api/routers/ingest.py
from __future__ import annotations
import uuid
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from mnemosine.api.deps import validate_api_key
from mnemosine.db.postgres import fetch_one, execute
from mnemosine.ingestion.pipeline import ingest_task

router = APIRouter(tags=["ingestion"])


class IngestRequest(BaseModel):
    text: str
    metadata: dict = {}


@router.post("/graphs/{graph_id}/ingest", status_code=202)
async def ingest(
    graph_id: str,
    body: IngestRequest,
    gid: str = Depends(validate_api_key),
):
    graph_row = await fetch_one(
        "SELECT llm_config FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if graph_row is None:
        raise HTTPException(status_code=404, detail="Graph not found")

    job_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.ingestion_jobs (id, graph_id) VALUES ($1, $2)",
        job_id, graph_id,
    )
    ingest_task.delay(graph_id, body.text, dict(graph_row["llm_config"]), job_id)
    return {"job_id": job_id}


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, _gid: str = Depends(validate_api_key)):
    row = await fetch_one(
        """SELECT id, status, created_at, completed_at, result, error
           FROM mnemosine_mgmt.ingestion_jobs WHERE id=$1""",
        job_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return dict(row)
```

**Step 6: Implementa api/routers/query.py**

```python
# mnemosine/api/routers/query.py
from fastapi import APIRouter, Depends, HTTPException
from mnemosine.api.deps import validate_api_key
from mnemosine.db.postgres import fetch_one
from mnemosine.models.query import QueryRequest, QueryResponse
from mnemosine.retrieval.pipeline import run_retrieval
from mnemosine.retrieval.formatters.registry import formatter_registry

router = APIRouter(prefix="/graphs", tags=["query"])


@router.post("/{graph_id}/query", response_model=QueryResponse)
async def query_graph(
    graph_id: str,
    body: QueryRequest,
    _gid: str = Depends(validate_api_key),
):
    graph_row = await fetch_one(
        "SELECT llm_config FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if graph_row is None:
        raise HTTPException(status_code=404, detail="Graph not found")

    if body.output_format not in formatter_registry.list_formats():
        raise HTTPException(
            status_code=422,
            detail=f"Unknown output_format '{body.output_format}'. "
                   f"Available: {formatter_registry.list_formats()}",
        )

    return await run_retrieval(
        graph_id=graph_id,
        request=body,
        llm_config_dict=dict(graph_row["llm_config"]),
    )


@router.get("/{graph_id}/query/formats")
async def list_formats(graph_id: str, _gid: str = Depends(validate_api_key)):
    return {"formats": formatter_registry.list_formats()}
```

**Step 7: Implementa api/main.py**

```python
# mnemosine/api/main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI
from mnemosine.db.postgres import get_pool, close_pool
from mnemosine.api.routers import graphs, ontology, ingest, query


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_pool()
    yield
    await close_pool()


app = FastAPI(title="Mnemosine", version="0.1.0", lifespan=lifespan)

app.include_router(graphs.router)
app.include_router(ontology.router)
app.include_router(ingest.router)
app.include_router(query.router)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready():
    try:
        pool = await get_pool()
        await pool.fetchval("SELECT 1")
        return {"status": "ok"}
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail=str(e))
```

**Step 8: Esegui i test**

```bash
pytest tests/unit/test_api_routers.py -v
```
Expected: 3 PASSED

**Step 9: Esegui tutti gli unit test**

```bash
pytest tests/unit/ -v
```
Expected: tutti PASSED

**Step 10: Commit**

```bash
git add mnemosine/api/ tests/unit/test_api_routers.py
git commit -m "feat: FastAPI routers and app (graphs, ontology, ingest, query)"
```

---

## Task 15: Integration tests

**Files:**
- Create: `tests/integration/conftest.py`
- Create: `tests/integration/test_ingestion.py`
- Create: `tests/integration/test_query.py`

> **Prerequisito:** avere Docker Compose test in esecuzione:
> ```bash
> docker compose -f docker-compose.test.yml up -d
> ```

**Step 1: Crea conftest.py**

```python
# tests/integration/conftest.py
import asyncio
import pytest
import asyncpg
from httpx import AsyncClient
from mnemosine.api.main import app

TEST_DB_URL = "postgresql://mnemosine_test:mnemosine_test@localhost:5433/mnemosine_test"


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session", autouse=True)
async def setup_db():
    conn = await asyncpg.connect(TEST_DB_URL)
    # carica migration
    with open("mnemosine/db/migrations/001_mgmt_schema.sql") as f:
        sql = f.read()
    await conn.execute(sql)
    await conn.close()


@pytest.fixture
async def client():
    async with AsyncClient(app=app, base_url="http://test") as c:
        yield c
```

**Step 2: Scrivi test di ingestion**

```python
# tests/integration/test_ingestion.py
import pytest
import asyncio


@pytest.mark.integration
async def test_full_ingestion_flow(client):
    # 1. crea graph
    resp = await client.post("/graphs", json={
        "name": "test-graph",
        "llm_config": {
            "extraction": {
                "provider": "openai",
                "base_url": "https://api.openai.com/v1",
                "model": "gpt-4o-mini",
                "api_key": "test",
            },
            "embedding": {
                "provider": "openai",
                "base_url": "https://api.openai.com/v1",
                "model": "text-embedding-3-small",
                "api_key": "test",
            },
        },
    })
    assert resp.status_code == 201
    api_key = resp.json()["api_key"]
    graph_id = resp.json()["graph_id"]
    headers = {"X-API-Key": api_key}

    # 2. carica ontologia
    with open("tests/fixtures/medical_ontology.yaml") as f:
        ontology = f.read()
    resp = await client.put(
        f"/graphs/{graph_id}/ontology",
        json={"yaml_content": ontology},
        headers=headers,
    )
    assert resp.status_code == 200

    # 3. avvia ingestion
    resp = await client.post(
        f"/graphs/{graph_id}/ingest",
        json={"text": "Il paziente Mario Rossi è stato diagnosticato con asma bronchiale."},
        headers=headers,
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    # 4. polling job (max 30s)
    for _ in range(30):
        await asyncio.sleep(1)
        resp = await client.get(f"/jobs/{job_id}", headers=headers)
        status = resp.json()["status"]
        if status in ("completed", "failed"):
            break

    assert resp.json()["status"] == "completed"
```

**Step 3: Scrivi test di query**

```python
# tests/integration/test_query.py
import pytest


@pytest.mark.integration
async def test_query_returns_subgraph(client, api_key, graph_id):
    headers = {"X-API-Key": api_key}
    resp = await client.post(
        f"/graphs/{graph_id}/query",
        json={
            "query": "quali patologie ha Mario Rossi?",
            "strategy": "hybrid",
            "generate": False,
            "output_format": "json",
        },
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "subgraph" in data


@pytest.mark.integration
async def test_query_dot_format(client, api_key, graph_id):
    headers = {"X-API-Key": api_key}
    resp = await client.post(
        f"/graphs/{graph_id}/query",
        json={
            "query": "entità nel grafo",
            "strategy": "khop",
            "generate": False,
            "output_format": "dot",
        },
        headers=headers,
    )
    assert resp.status_code == 200
    assert "digraph" in resp.json()["subgraph"]
```

**Step 4: Crea fixture ontologia per i test**

```bash
mkdir -p tests/fixtures
```

Copia il contenuto dell'esempio completo da `ontology-format.md` in `tests/fixtures/medical_ontology.yaml`.

**Step 5: Esegui integration tests**

```bash
pytest tests/integration/ -v -m integration
```

**Step 6: Commit finale**

```bash
git add tests/integration/ tests/fixtures/
git commit -m "test: integration tests for ingestion and query pipelines"
```

---

## Task 16: Docker Compose — finalizzazione e run

**Files:**
- Modify: `docker-compose.yml` (aggiunta healthcheck api, entrypoint migration)
- Create: `mnemosine/db/init.py` (script di init DB al boot)

**Step 1: Crea script di init DB**

```python
# mnemosine/db/init.py
"""Eseguito al boot dell'api container per applicare le migration."""
import asyncio
import asyncpg
from mnemosine.config import settings


async def run_migrations():
    conn = await asyncpg.connect(settings.database_url)
    with open("mnemosine/db/migrations/001_mgmt_schema.sql") as f:
        sql = f.read()
    await conn.execute(sql)
    await conn.close()
    print("Migrations applied.")


if __name__ == "__main__":
    asyncio.run(run_migrations())
```

**Step 2: Aggiorna Dockerfile con entrypoint**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y libpq-dev gcc && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install -e ".[dev]"

COPY . .

CMD ["sh", "-c", "python -m mnemosine.db.init && uvicorn mnemosine.api.main:app --host 0.0.0.0 --port 8000"]
```

**Step 3: Verifica avvio completo**

```bash
docker compose up --build -d
docker compose logs api
```
Expected: `Migrations applied.` e `Uvicorn running on http://0.0.0.0:8000`

**Step 4: Smoke test**

```bash
curl http://localhost:8000/health
```
Expected: `{"status":"ok"}`

**Step 5: Commit**

```bash
git add mnemosine/db/init.py Dockerfile docker-compose.yml
git commit -m "chore: migration runner and Docker Compose finalization"
```

---

## Riepilogo task e ordine di esecuzione

| # | Task | Dipendenze |
|---|---|---|
| 1 | Project scaffolding | — |
| 2 | Pydantic models + config | 1 |
| 3 | DB schema + connection | 2 |
| 4 | AGE helper | 3 |
| 5 | pgvector helper | 3 |
| 6 | LLM client | 2 |
| 7 | Auth middleware | 3 |
| 8 | Ingestion chunker | 2 |
| 9 | Ingestion resolver | 2 |
| 10 | Ingestion writer + pipeline | 4, 5, 6, 8, 9 |
| 11 | Formatter registry | 2 |
| 12 | Retrieval strategies | 4, 5, 11 |
| 13 | Retrieval pipeline | 6, 12 |
| 14 | API routers + main | 7, 10, 13 |
| 15 | Integration tests | 14 |
| 16 | Docker finalization | 14, 15 |
