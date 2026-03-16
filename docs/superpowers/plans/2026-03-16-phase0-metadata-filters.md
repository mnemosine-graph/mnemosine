# Phase 0 — Metadata Ingestion & Property Filters Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Propagare i metadata di ingestion come properties dei nodi AGE e abilitare il filtro per properties nelle query.

**Architecture:** Nuova colonna `metadata JSONB` su `node_embeddings` (con merge array-union per chiave su re-ingestion). Il filtro agisce su due livelli: seed filter inline in SQL (pgvector) e post-filter sul subgraph (dopo enrichment da AGE).

**Tech Stack:** Python 3.12, FastAPI, Celery, asyncpg, PostgreSQL/AGE/pgvector, pytest-asyncio.

**Spec:** `docs/superpowers/specs/2026-03-16-phase0-metadata-filters-design.md`

---

## Chunk 1: Storage layer

### Task 1: DB Migration

**Files:**
- Create: `mnemosine/db/migrations/005_add_metadata_to_embeddings.sql`

- [ ] **Step 1: Verifica numerazione migration**

```bash
ls mnemosine/db/migrations/
```

Confirma che il numero più alto sia `004`. Se diverso, adatta il nome del file.

- [ ] **Step 2: Crea il file migration**

```sql
-- 005_add_metadata_to_embeddings.sql
-- Adds per-entity metadata column for tenant isolation and provenance filtering.

ALTER TABLE mnemosine_mgmt.node_embeddings
    ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}';

CREATE INDEX IF NOT EXISTS node_embeddings_metadata_gin
    ON mnemosine_mgmt.node_embeddings USING gin(metadata);
```

- [ ] **Step 3: Commit**

```bash
git add mnemosine/db/migrations/005_add_metadata_to_embeddings.sql
git commit -m "feat: add metadata JSONB column to node_embeddings"
```

---

### Task 2: Storage helpers — `_merge_metadata`, `upsert_embedding`, `build_search_query`

**Files:**
- Modify: `mnemosine/db/vector.py`
- Modify: `tests/unit/test_vector_helper.py`

#### Step 2.1 — `_merge_metadata`

- [ ] **Step 1: Scrivi il test per `_merge_metadata`**

Aggiungi in fondo a `tests/unit/test_vector_helper.py`:

```python
from mnemosine.db.vector import _merge_metadata


def test_merge_metadata_unions_arrays() -> None:
    old = {"tenant": ["acme"]}
    new = {"tenant": ["globex"]}
    result = _merge_metadata(old, new)
    assert result == {"tenant": ["acme", "globex"]}


def test_merge_metadata_deduplicates() -> None:
    old = {"tenant": ["acme", "globex"]}
    new = {"tenant": ["acme"]}
    result = _merge_metadata(old, new)
    assert result == {"tenant": ["acme", "globex"]}


def test_merge_metadata_adds_new_keys() -> None:
    old = {"tenant": ["acme"]}
    new = {"source": ["doc-1"]}
    result = _merge_metadata(old, new)
    assert result == {"tenant": ["acme"], "source": ["doc-1"]}


def test_merge_metadata_empty_old() -> None:
    result = _merge_metadata({}, {"tenant": ["acme"]})
    assert result == {"tenant": ["acme"]}


def test_merge_metadata_empty_new() -> None:
    result = _merge_metadata({"tenant": ["acme"]}, {})
    assert result == {"tenant": ["acme"]}


def test_merge_metadata_both_empty() -> None:
    assert _merge_metadata({}, {}) == {}
```

- [ ] **Step 2: Esegui per verificare che fallisca**

```bash
uv run pytest tests/unit/test_vector_helper.py::test_merge_metadata_unions_arrays -v
```

Atteso: `ImportError: cannot import name '_merge_metadata'`

- [ ] **Step 3: Implementa `_merge_metadata` in `mnemosine/db/vector.py`**

Aggiungi in cima al file (dopo gli import esistenti):

```python
import json
import re


def _merge_metadata(
    old: dict[str, list[str]],
    new: dict[str, list[str]],
) -> dict[str, list[str]]:
    """Merge two metadata dicts by taking the union of each key's array.

    Args:
        old: Existing metadata dict (keys map to lists of strings).
        new: Incoming metadata dict to merge in.

    Returns:
        New dict where each key's value is the deduplicated union of both arrays,
        preserving insertion order.
    """
    all_keys = old.keys() | new.keys()
    return {
        k: list(dict.fromkeys(old.get(k, []) + new.get(k, [])))
        for k in all_keys
    }
```

- [ ] **Step 4: Esegui i test**

```bash
uv run pytest tests/unit/test_vector_helper.py -v
```

Atteso: tutti i test passano.

- [ ] **Step 5: Commit**

```bash
git add mnemosine/db/vector.py tests/unit/test_vector_helper.py
git commit -m "feat: add _merge_metadata helper for array-union metadata merge"
```

#### Step 2.2 — `build_search_query` con filtri

- [ ] **Step 1: Scrivi i test per `build_search_query` con filtri**

Aggiungi in `tests/unit/test_vector_helper.py`:

```python
def test_build_search_query_no_filter_unchanged() -> None:
    """Without filters, query must not contain metadata conditions."""
    sql, params = build_search_query("uuid-1", [0.1], 5)
    assert "metadata" not in sql
    assert len(params) == 3  # vec_str, graph_id, top_k


def test_build_search_query_single_value_filter() -> None:
    """Single filter key+value adds one AND clause with bound params."""
    sql, params = build_search_query(
        "uuid-1", [0.1], 5,
        filters={"tenant": ["acme"]},
    )
    assert "metadata" in sql
    assert "tenant" in params  # key is a bound parameter
    assert '["acme"]' in params  # value is a bound parameter
    assert "$4" in sql
    assert "$5" in sql
    # No string interpolation of key or value
    assert "acme" not in sql


def test_build_search_query_multi_value_or_filter() -> None:
    """Multiple values for same key produce OR clauses."""
    sql, params = build_search_query(
        "uuid-1", [0.1], 5,
        filters={"tenant": ["acme", "globex"]},
    )
    assert sql.count("@>") == 2
    assert " OR " in sql
    assert '["acme"]' in params
    assert '["globex"]' in params


def test_build_search_query_multi_key_and_filter() -> None:
    """Multiple filter keys produce AND clauses."""
    sql, params = build_search_query(
        "uuid-1", [0.1], 5,
        filters={"tenant": ["acme"], "source": ["doc-1"]},
    )
    assert sql.count("AND") >= 2  # graph_id AND + at least one filter AND
    assert "tenant" in params
    assert "source" in params


def test_build_search_query_invalid_key_raises() -> None:
    """Filter keys with non-alphanumeric chars must raise ValueError."""
    import pytest
    with pytest.raises(ValueError, match="Invalid filter key"):
        build_search_query("uuid-1", [0.1], 5, filters={"bad-key!": ["v"]})


def test_build_search_query_jsonb_cast_in_sql() -> None:
    """Values must be cast to jsonb in SQL, keys cast to text."""
    sql, _ = build_search_query("uuid-1", [0.1], 5, filters={"tenant": ["acme"]})
    assert "::jsonb" in sql
    assert "::text" in sql
```

- [ ] **Step 2: Esegui per verificare che falliscano**

```bash
uv run pytest tests/unit/test_vector_helper.py -k "filter" -v
```

Atteso: tutti falliscono (parametro `filters` non esiste).

- [ ] **Step 3: Aggiorna `build_search_query` in `mnemosine/db/vector.py`**

Sostituisci la funzione esistente:

```python
def build_search_query(
    graph_id: str,
    embedding: list[float],
    top_k: int,
    filters: dict[str, list[str]] | None = None,
) -> tuple[str, tuple[object, ...]]:
    """Build a pgvector cosine similarity search query with optional metadata filters.

    Args:
        graph_id: UUID string of the knowledge graph to search within.
        embedding: Query vector as a list of floats.
        top_k: Number of nearest neighbours to return.
        filters: Optional dict of metadata filters. Each key maps to a list of
            accepted values (OR semantics). Multiple keys are ANDed together.
            Keys must contain only alphanumeric characters and underscores.

    Returns:
        Tuple of (sql_string, params_tuple) ready for asyncpg.

    Raises:
        ValueError: If a filter key contains invalid characters.
    """
    vec_str = "[" + ",".join(str(x) for x in embedding) + "]"
    params: list[object] = [vec_str, graph_id, top_k]

    filter_sql = ""
    if filters:
        clauses: list[str] = []
        for key, values in filters.items():
            if not re.fullmatch(r"[a-zA-Z0-9_]+", key):
                raise ValueError(f"Invalid filter key: {key!r}")
            key_idx = len(params) + 1
            params.append(key)
            or_parts: list[str] = []
            for value in values:
                val_idx = len(params) + 1
                params.append(json.dumps([value]))
                or_parts.append(f"metadata->${key_idx}::text @> ${val_idx}::jsonb")
            clauses.append("(" + " OR ".join(or_parts) + ")")
        filter_sql = "\n        AND " + "\n        AND ".join(clauses)

    sql = f"""
        SELECT entity_id, entity_name, entity_class, description,
               1 - (embedding <=> $1::vector) AS similarity
        FROM mnemosine_mgmt.node_embeddings
        WHERE graph_id = $2{filter_sql}
        ORDER BY embedding <=> $1::vector
        LIMIT $3
    """
    return sql, tuple(params)
```

- [ ] **Step 4: Aggiorna anche `vector_search` per passare `filters`**

Sostituisci la funzione `vector_search`:

```python
async def vector_search(
    graph_id: str,
    embedding: list[float],
    top_k: int,
    filters: dict[str, list[str]] | None = None,
) -> list[dict[str, object]]:
    """Search for the top-k most similar entities using cosine similarity.

    Args:
        graph_id: UUID string of the knowledge graph.
        embedding: Query vector.
        top_k: Number of results to return.
        filters: Optional metadata filters (see build_search_query).

    Returns:
        List of dicts with keys: entity_id, entity_name, entity_class, similarity.
    """
    sql, params = build_search_query(graph_id, embedding, top_k, filters)
    rows = await fetch_all(sql, *params)
    return [dict(r) for r in rows]
```

- [ ] **Step 5: Esegui tutti i test del vector helper**

```bash
uv run pytest tests/unit/test_vector_helper.py -v
```

Atteso: tutti passano.

#### Step 2.3 — `upsert_embedding` con metadata merge

- [ ] **Step 1: Scrivi i test per `upsert_embedding` con metadata**

Aggiungi in `tests/unit/test_vector_helper.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch, call


@pytest.mark.asyncio
async def test_upsert_embedding_merges_metadata_with_existing() -> None:
    """upsert_embedding must fetch existing metadata and array-union merge it."""
    existing_row = {"metadata": {"tenant": ["acme"]}}
    with (
        patch("mnemosine.db.vector.fetch_one", new_callable=AsyncMock, return_value=existing_row),
        patch("mnemosine.db.vector.execute", new_callable=AsyncMock) as mock_exec,
    ):
        from mnemosine.db.vector import upsert_embedding
        await upsert_embedding(
            graph_id="g1",
            entity_id="e1",
            entity_name="Mario",
            entity_class="Person",
            description="desc",
            embedding=[0.1, 0.2],
            metadata={"tenant": ["globex"]},
        )

    sql_call = mock_exec.call_args[0][0]
    args = mock_exec.call_args[0]
    # merged metadata should be {"tenant": ["acme", "globex"]}
    import json
    merged = json.loads(args[-1])  # last param is merged_meta JSON string
    assert merged == {"tenant": ["acme", "globex"]}


@pytest.mark.asyncio
async def test_upsert_embedding_empty_metadata_on_new_entity() -> None:
    """When no existing row and no metadata, metadata is stored as {}."""
    with (
        patch("mnemosine.db.vector.fetch_one", new_callable=AsyncMock, return_value=None),
        patch("mnemosine.db.vector.execute", new_callable=AsyncMock) as mock_exec,
    ):
        from mnemosine.db.vector import upsert_embedding
        await upsert_embedding(
            graph_id="g1",
            entity_id="e1",
            entity_name="Mario",
            entity_class="Person",
            description="desc",
            embedding=[0.1],
        )

    import json
    args = mock_exec.call_args[0]
    merged = json.loads(args[-1])
    assert merged == {}


@pytest.mark.asyncio
async def test_upsert_embedding_backward_compatible_no_metadata_param() -> None:
    """upsert_embedding works without metadata param (default None)."""
    with (
        patch("mnemosine.db.vector.fetch_one", new_callable=AsyncMock, return_value=None),
        patch("mnemosine.db.vector.execute", new_callable=AsyncMock),
    ):
        from mnemosine.db.vector import upsert_embedding
        # Must not raise
        await upsert_embedding("g1", "e1", "Mario", "Person", "desc", [0.1])
```

- [ ] **Step 2: Esegui per verificare che falliscano**

```bash
uv run pytest tests/unit/test_vector_helper.py -k "upsert" -v
```

Atteso: `TypeError` — `upsert_embedding` non ha il parametro `metadata`.

- [ ] **Step 3: Aggiorna `upsert_embedding` in `mnemosine/db/vector.py`**

Aggiungi `fetch_one` agli import da postgres:

```python
from mnemosine.db.postgres import execute, fetch_all, fetch_one
```

Sostituisci la funzione `upsert_embedding`:

```python
async def upsert_embedding(
    graph_id: str,
    entity_id: str,
    entity_name: str,
    entity_class: str,
    description: str,
    embedding: list[float],
    metadata: dict[str, list[str]] | None = None,
) -> None:
    """Insert or update an entity's embedding vector and metadata.

    Metadata is merged with any existing metadata using array-union per key,
    so that an entity ingested by multiple jobs accumulates all tenant values.

    Args:
        graph_id: UUID string of the knowledge graph.
        entity_id: Unique slug identifier for the entity.
        entity_name: Human-readable entity name.
        entity_class: Ontology class label for the entity.
        description: Short textual description of the entity.
        embedding: Vector representation of the entity.
        metadata: Optional dict of metadata arrays to associate with this entity.
    """
    metadata = metadata or {}

    existing_row = await fetch_one(
        "SELECT metadata FROM mnemosine_mgmt.node_embeddings WHERE graph_id=$1 AND entity_id=$2",
        graph_id,
        entity_id,
    )
    existing_meta: dict[str, list[str]] = dict(existing_row["metadata"]) if existing_row else {}
    merged_meta = _merge_metadata(existing_meta, metadata)

    vec_str = "[" + ",".join(str(x) for x in embedding) + "]"
    await execute(
        """
        INSERT INTO mnemosine_mgmt.node_embeddings
            (graph_id, entity_id, entity_name, entity_class, description, embedding, metadata, updated_at)
        VALUES ($1, $2, $3, $4, $5, $6::vector, $7::jsonb, now())
        ON CONFLICT (graph_id, entity_id)
        DO UPDATE SET entity_name  = EXCLUDED.entity_name,
                      entity_class = EXCLUDED.entity_class,
                      description  = EXCLUDED.description,
                      embedding    = EXCLUDED.embedding,
                      metadata     = $7::jsonb,
                      updated_at   = now()
        """,
        graph_id,
        entity_id,
        entity_name,
        entity_class,
        description,
        vec_str,
        json.dumps(merged_meta),
    )
```

- [ ] **Step 4: Esegui tutti i test**

```bash
uv run pytest tests/unit/test_vector_helper.py -v
```

Atteso: tutti passano.

- [ ] **Step 5: Esegui lint**

```bash
task lint
```

- [ ] **Step 6: Commit**

```bash
git add mnemosine/db/vector.py tests/unit/test_vector_helper.py
git commit -m "feat: extend vector helpers with metadata merge and filter support"
```

---

## Chunk 2: Ingestion path

### Task 3: Ingest router — parse e validazione metadata

**Files:**
- Modify: `mnemosine/api/routers/ingest.py`
- Modify: `tests/unit/test_ingest_router.py`

- [ ] **Step 1: Scrivi i test per validazione metadata**

Aggiungi in fondo a `tests/unit/test_ingest_router.py`:

```python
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
```

- [ ] **Step 2: Esegui per verificare che falliscano**

```bash
uv run pytest tests/unit/test_ingest_router.py -k "metadata" -v
```

Atteso: i test falliscono.

- [ ] **Step 3: Aggiorna `mnemosine/api/routers/ingest.py`**

Aggiungi `import json` agli import esistenti (già presente — verifica). Aggiungi le costanti e l'helper di validazione prima della route:

```python
import json

RESERVED_METADATA_KEYS: frozenset[str] = frozenset({"id", "name", "_description"})


def _parse_and_normalize_metadata(raw: str) -> dict[str, list[str]]:
    """Parse, validate, and normalize a metadata JSON string.

    Args:
        raw: JSON string expected to be a dict[str, str | list[str]].

    Returns:
        Normalized metadata with all values as list[str].

    Raises:
        HTTPException: 422 for malformed JSON, wrong types, or reserved keys.
    """
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(status_code=422, detail="metadata must be a valid JSON object")

    if not isinstance(parsed, dict):
        raise HTTPException(status_code=422, detail="metadata must be a JSON object")

    normalized: dict[str, list[str]] = {}
    for key, value in parsed.items():
        if key in RESERVED_METADATA_KEYS:
            raise HTTPException(status_code=422, detail=f"metadata key '{key}' is reserved")
        if isinstance(value, str):
            normalized[key] = [value]
        elif isinstance(value, list) and all(isinstance(v, str) for v in value):
            normalized[key] = list(value)
        else:
            raise HTTPException(
                status_code=422,
                detail="metadata values must be strings or arrays of strings",
            )
    return normalized
```

Aggiorna la funzione `ingest` — aggiungi la validazione metadata **prima** del `INSERT` sul DB, e aggiorna la chiamata a `ingest_task.delay`:

```python
@router.post(
    "/graphs/{graph_id}/ingest",
    status_code=202,
    dependencies=[Depends(require_permission("write"))],
)
async def ingest(
    graph_id: str,
    file: UploadFile = File(...),  # noqa: B008
    metadata: str = Form("{}"),  # noqa: B008
) -> dict[str, str]:
    """Start an asynchronous ingestion job from an uploaded file.

    Args:
        graph_id: UUID of the knowledge graph.
        file: Uploaded text file (.txt or .md).
        metadata: Optional JSON string with additional metadata.
            Keys must not be reserved ('id', 'name', '_description').
            Values must be strings or arrays of strings.

    Returns:
        Dict with the created job_id.

    Raises:
        HTTPException: 422 if file type is unsupported, file is empty,
            file exceeds size limit, file is not valid UTF-8, or metadata is invalid.
        HTTPException: 404 if graph not found.
    """
    safe_filename = os.path.basename(file.filename or "unknown")
    ext = os.path.splitext(safe_filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported file type '{ext}'. "
            f"Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=422, detail="File is empty")

    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=422,
            detail=f"File exceeds maximum size of {MAX_FILE_SIZE} bytes",
        )

    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=422, detail="File is not valid UTF-8 text"
        ) from None

    # Validate and normalize metadata before any DB writes.
    normalized_metadata = _parse_and_normalize_metadata(metadata)

    graph_row = await fetch_one(
        "SELECT llm_config FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if graph_row is None:
        raise HTTPException(status_code=404, detail="Graph not found")

    job_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.ingestion_jobs (id, graph_id, file_name) VALUES ($1, $2, $3)",
        job_id,
        graph_id,
        safe_filename,
    )
    llm_config = graph_row["llm_config"]
    if isinstance(llm_config, str):
        llm_config = json.loads(llm_config)
    ingest_task.delay(graph_id, text, dict(llm_config), job_id, normalized_metadata)
    logger.info(
        "ingestion.job_created",
        graph_id=graph_id,
        job_id=job_id,
        file_name=safe_filename,
    )
    return {"job_id": job_id}
```

- [ ] **Step 4: Esegui i test del router**

```bash
uv run pytest tests/unit/test_ingest_router.py -v
```

Atteso: tutti passano.

- [ ] **Step 5: Lint**

```bash
task lint
```

- [ ] **Step 6: Commit**

```bash
git add mnemosine/api/routers/ingest.py tests/unit/test_ingest_router.py
git commit -m "feat: parse and propagate metadata in ingest router"
```

---

### Task 4: Ingestion pipeline — propagazione metadata

**Files:**
- Modify: `mnemosine/ingestion/pipeline.py`
- Modify: `tests/unit/test_ingestion_pipeline.py`

- [ ] **Step 1: Scrivi i test per propagazione metadata**

Aggiungi in fondo a `tests/unit/test_ingestion_pipeline.py`:

```python
@pytest.mark.asyncio
async def test_run_ingestion_merges_metadata_into_entity_props() -> None:
    """metadata dict must appear in props passed to merge_entity."""
    from mnemosine.models.extraction import ExtractionEntity, ExtractionOutput

    with (
        patch(
            "mnemosine.ingestion.pipeline.fetch_one",
            new_callable=AsyncMock,
            return_value={"yaml_content": _ONTOLOGY_YAML},
        ),
        patch("mnemosine.ingestion.pipeline.vector_search", new_callable=AsyncMock, return_value=[]),
        patch("mnemosine.ingestion.pipeline.LLMClient") as mock_llm_cls,
        patch("mnemosine.ingestion.pipeline.merge_entity", new_callable=AsyncMock) as mock_merge,
        patch("mnemosine.ingestion.pipeline.merge_edge", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.upsert_embedding", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
    ):
        mock_llm = AsyncMock()
        mock_llm.extract.return_value = ExtractionOutput(
            entities=[
                ExtractionEntity(
                    id="person_mario",
                    name="Mario",
                    class_="Person",
                    text_span="Mario",
                    description="desc",
                    properties={"age": 30},
                )
            ],
            relations=[],
        )
        mock_llm.embed.return_value = [0.1] * 1536
        mock_llm_cls.return_value = mock_llm

        await run_ingestion(
            graph_id="test-uuid",
            text="Mario è una persona.",
            llm_config_dict=_LLM_CONFIG_DICT,
            metadata={"tenant": ["acme"]},
        )

    call_args = mock_merge.call_args
    props = call_args.kwargs.get("properties") or call_args[0][3]
    assert props.get("tenant") == ["acme"]


@pytest.mark.asyncio
async def test_run_ingestion_metadata_wins_over_llm_props() -> None:
    """metadata key overrides extracted property of same name."""
    from mnemosine.models.extraction import ExtractionEntity, ExtractionOutput

    with (
        patch(
            "mnemosine.ingestion.pipeline.fetch_one",
            new_callable=AsyncMock,
            return_value={"yaml_content": _ONTOLOGY_YAML},
        ),
        patch("mnemosine.ingestion.pipeline.vector_search", new_callable=AsyncMock, return_value=[]),
        patch("mnemosine.ingestion.pipeline.LLMClient") as mock_llm_cls,
        patch("mnemosine.ingestion.pipeline.merge_entity", new_callable=AsyncMock) as mock_merge,
        patch("mnemosine.ingestion.pipeline.merge_edge", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.upsert_embedding", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
    ):
        mock_llm = AsyncMock()
        mock_llm.extract.return_value = ExtractionOutput(
            entities=[
                ExtractionEntity(
                    id="e1",
                    name="X",
                    class_="Person",
                    text_span="X",
                    description="desc",
                    properties={"source": ["llm-extracted"]},
                )
            ],
            relations=[],
        )
        mock_llm.embed.return_value = [0.1] * 1536
        mock_llm_cls.return_value = mock_llm

        await run_ingestion(
            graph_id="test-uuid",
            text="X è qualcosa.",
            llm_config_dict=_LLM_CONFIG_DICT,
            metadata={"source": ["metadata-wins"]},
        )

    call_args = mock_merge.call_args
    props = call_args.kwargs.get("properties") or call_args[0][3]
    assert props.get("source") == ["metadata-wins"]


@pytest.mark.asyncio
async def test_run_ingestion_passes_metadata_to_upsert_embedding() -> None:
    """metadata must be forwarded to upsert_embedding."""
    from mnemosine.models.extraction import ExtractionEntity, ExtractionOutput

    with (
        patch(
            "mnemosine.ingestion.pipeline.fetch_one",
            new_callable=AsyncMock,
            return_value={"yaml_content": _ONTOLOGY_YAML},
        ),
        patch("mnemosine.ingestion.pipeline.vector_search", new_callable=AsyncMock, return_value=[]),
        patch("mnemosine.ingestion.pipeline.LLMClient") as mock_llm_cls,
        patch("mnemosine.ingestion.pipeline.merge_entity", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.merge_edge", new_callable=AsyncMock),
        patch("mnemosine.ingestion.pipeline.upsert_embedding", new_callable=AsyncMock) as mock_upsert,
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
    ):
        mock_llm = AsyncMock()
        mock_llm.extract.return_value = ExtractionOutput(
            entities=[
                ExtractionEntity(
                    id="e1", name="X", class_="Person",
                    text_span="X", description="desc", properties={},
                )
            ],
            relations=[],
        )
        mock_llm.embed.return_value = [0.1] * 1536
        mock_llm_cls.return_value = mock_llm

        await run_ingestion(
            graph_id="test-uuid",
            text="X.",
            llm_config_dict=_LLM_CONFIG_DICT,
            metadata={"tenant": ["acme"]},
        )

    call_kwargs = mock_upsert.call_args.kwargs
    assert call_kwargs.get("metadata") == {"tenant": ["acme"]}


def test_ingest_task_backward_compatible_no_metadata_arg() -> None:
    """ingest_task.run() without metadata arg must not raise (backward compat)."""
    with (
        patch("mnemosine.ingestion.pipeline.execute", new_callable=AsyncMock),
        patch(
            "mnemosine.ingestion.pipeline.run_ingestion",
            new_callable=AsyncMock,
            return_value={"entities_created": 0, "relations_created": 0},
        ),
        patch("mnemosine.ingestion.pipeline.close_pool", new_callable=AsyncMock),
    ):
        # 4 args (no metadata) — must not raise
        ingest_task.run("graph-id", "text", _LLM_CONFIG_DICT, "job-id")
```

- [ ] **Step 2: Esegui per verificare che falliscano**

```bash
uv run pytest tests/unit/test_ingestion_pipeline.py -k "metadata" -v
```

Atteso: `TypeError` — `run_ingestion` non accetta `metadata`.

- [ ] **Step 3: Aggiorna `mnemosine/ingestion/pipeline.py`**

Aggiorna la firma di `run_ingestion`:

```python
async def run_ingestion(
    graph_id: str,
    text: str,
    llm_config_dict: dict[str, object],
    metadata: dict[str, list[str]] | None = None,
) -> dict[str, int]:
    """Run the full ingestion pipeline for a piece of text.

    Chunks the text, extracts entities/relations via LLM (with entity seeding),
    resolves against existing entities, and writes to AGE + pgvector.

    Args:
        graph_id: UUID string of the target knowledge graph.
        text: Raw text content to ingest.
        llm_config_dict: LLMConfig serialised as a dict.
        metadata: Optional metadata to attach to all extracted entities.
            Values must already be normalized to list[str].

    Returns:
        Dict with 'entities_created' and 'relations_created' counts.
    """
```

Aggiorna il blocco `props` (righe 93-98):

```python
        for entity in resolved_output.entities:
            props: dict[str, object] = {
                "id": entity.id,
                "name": entity.name,
                "_description": entity.description,
                **entity.properties,
                **(metadata or {}),
            }
            await merge_entity(graph_id, entity.id, entity.class_, props)
            total_entities += 1
            if entity.id in embeddings:
                await upsert_embedding(
                    graph_id,
                    entity.id,
                    entity.name,
                    entity.class_,
                    entity.description,
                    embeddings[entity.id],
                    metadata=metadata or {},
                )
```

Aggiorna la firma di `ingest_task`:

```python
@celery_app.task(bind=True, max_retries=3, default_retry_delay=30)  # type: ignore[misc, unused-ignore]
def ingest_task(
    self: object,
    graph_id: str,
    text: str,
    llm_config_dict: dict[str, object],
    job_id: str,
    metadata: dict[str, list[str]] | None = None,
) -> None:
    """Celery task: run ingestion and update job status in the DB."""

    async def _run() -> None:
        try:
            await execute(
                "UPDATE mnemosine_mgmt.ingestion_jobs SET status='running' WHERE id=$1",
                job_id,
            )
            try:
                result = await run_ingestion(graph_id, text, llm_config_dict, metadata)
                await execute(
                    """UPDATE mnemosine_mgmt.ingestion_jobs
                       SET status='completed', completed_at=now(), result=$1
                       WHERE id=$2""",
                    json.dumps(result),
                    job_id,
                )
            except Exception as exc:
                await execute(
                    """UPDATE mnemosine_mgmt.ingestion_jobs
                       SET status='failed', completed_at=now(), error=$1
                       WHERE id=$2""",
                    str(exc),
                    job_id,
                )
                raise
        finally:
            await close_pool()

    asyncio.run(_run())
```

- [ ] **Step 4: Esegui tutti i test della pipeline**

```bash
uv run pytest tests/unit/test_ingestion_pipeline.py -v
```

Atteso: tutti passano.

- [ ] **Step 5: Lint**

```bash
task lint
```

- [ ] **Step 6: Commit**

```bash
git add mnemosine/ingestion/pipeline.py tests/unit/test_ingestion_pipeline.py
git commit -m "feat: propagate metadata through ingestion pipeline to AGE and pgvector"
```

---

## Chunk 3: Query path

### Task 5: QueryOptions con filters

**Files:**
- Modify: `mnemosine/models/query.py`
- Modify: `tests/unit/test_models.py`

- [ ] **Step 1: Scrivi test per `QueryOptions.filters`**

Controlla se `tests/unit/test_models.py` esiste, poi aggiungi:

```python
from mnemosine.models.query import QueryOptions


def test_query_options_filters_default_empty() -> None:
    opts = QueryOptions()
    assert opts.filters == {}


def test_query_options_filters_accepts_scalar_string() -> None:
    opts = QueryOptions(filters={"tenant": "acme"})
    assert opts.filters == {"tenant": "acme"}


def test_query_options_filters_accepts_list() -> None:
    opts = QueryOptions(filters={"tenant": ["acme", "globex"]})
    assert opts.filters == {"tenant": ["acme", "globex"]}


def test_query_options_filters_rejects_int_value() -> None:
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        QueryOptions(filters={"tenant": 42})
```

- [ ] **Step 2: Esegui per verificare che falliscano**

```bash
uv run pytest tests/unit/test_models.py -k "filters" -v
```

- [ ] **Step 3: Aggiorna `mnemosine/models/query.py`**

```python
from __future__ import annotations

from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field


class QueryOptions(BaseModel):
    max_hops: int = 2
    top_k: int = 10
    context_budget: int = 4000
    filters: dict[str, str | list[str]] = Field(default_factory=dict)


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


class CypherQueryRequest(BaseModel):
    cypher: str
    output_format: str = "json"


class CypherQueryResponse(BaseModel):
    rows: list[dict[str, Any]]
    columns: list[str]
    count: int
    formatted: str | None = None


class _CypherQueryResultRequired(TypedDict):
    rows: list[dict[str, Any]]
    columns: list[str]
    count: int


class CypherQueryResult(_CypherQueryResultRequired, total=False):
    formatted: str | None
```

- [ ] **Step 4: Esegui i test**

```bash
uv run pytest tests/unit/test_models.py -v
```

- [ ] **Step 5: Commit**

```bash
git add mnemosine/models/query.py tests/unit/test_models.py
git commit -m "feat: add filters field to QueryOptions"
```

---

### Task 6: Retrieval path — seeder + pipeline filter

**Files:**
- Modify: `mnemosine/retrieval/seeder.py`
- Modify: `mnemosine/retrieval/pipeline.py`
- Create: `tests/unit/test_retrieval_filter.py`

- [ ] **Step 1: Scrivi i test per `_normalize_filters` e `_apply_filters`**

Crea `tests/unit/test_retrieval_filter.py`:

```python
from __future__ import annotations

from mnemosine.retrieval.formatters.base import Subgraph, SubgraphEntity, SubgraphRelation


def _make_entity(id_: str, props: dict) -> SubgraphEntity:
    return SubgraphEntity(id=id_, name=id_, class_="T", properties=props)


def _make_relation(from_id: str, to_id: str) -> SubgraphRelation:
    return SubgraphRelation(relation="rel", from_id=from_id, to_id=to_id)


# --- _normalize_filters ---

def test_normalize_filters_scalar_to_list() -> None:
    from mnemosine.retrieval.pipeline import _normalize_filters
    result = _normalize_filters({"tenant": "acme"})
    assert result == {"tenant": ["acme"]}


def test_normalize_filters_list_unchanged() -> None:
    from mnemosine.retrieval.pipeline import _normalize_filters
    result = _normalize_filters({"tenant": ["acme", "globex"]})
    assert result == {"tenant": ["acme", "globex"]}


def test_normalize_filters_empty_unchanged() -> None:
    from mnemosine.retrieval.pipeline import _normalize_filters
    assert _normalize_filters({}) == {}


# --- _apply_filters ---

def test_apply_filters_noop_when_empty() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters
    e1 = _make_entity("e1", {"tenant": ["acme"]})
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {})
    assert len(subgraph.entities) == 1


def test_apply_filters_keeps_matching_entity() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters
    e1 = _make_entity("e1", {"tenant": ["acme"]})
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme"]})
    assert len(subgraph.entities) == 1


def test_apply_filters_removes_non_matching_entity() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters
    e1 = _make_entity("e1", {"tenant": ["globex"]})
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme"]})
    assert len(subgraph.entities) == 0


def test_apply_filters_or_semantics_for_values() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters
    e1 = _make_entity("e1", {"tenant": ["globex"]})
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme", "globex"]})
    assert len(subgraph.entities) == 1


def test_apply_filters_and_semantics_for_keys() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters
    # e1 has tenant but not source
    e1 = _make_entity("e1", {"tenant": ["acme"]})
    # e2 has both
    e2 = _make_entity("e2", {"tenant": ["acme"], "source": ["doc-1"]})
    subgraph = Subgraph(entities=[e1, e2], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme"], "source": ["doc-1"]})
    assert [e.id for e in subgraph.entities] == ["e2"]


def test_apply_filters_absent_key_excludes_entity() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters
    e1 = _make_entity("e1", {})  # no tenant property
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme"]})
    assert len(subgraph.entities) == 0


def test_apply_filters_removes_dangling_relations() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters
    e1 = _make_entity("e1", {"tenant": ["acme"]})
    e2 = _make_entity("e2", {"tenant": ["globex"]})
    r1 = _make_relation("e1", "e2")  # e2 will be removed
    r2 = _make_relation("e1", "e1")  # both survive... wait, only e1 survives
    subgraph = Subgraph(entities=[e1, e2], relations=[r1, r2])
    _apply_filters(subgraph, {"tenant": ["acme"]})
    assert [e.id for e in subgraph.entities] == ["e1"]
    # r1 references e2 (removed) — must be dropped
    assert r1 not in subgraph.relations
    # r2 is self-loop on e1 — must be kept
    assert r2 in subgraph.relations


def test_apply_filters_multi_tenant_entity_included() -> None:
    from mnemosine.retrieval.pipeline import _apply_filters
    e1 = _make_entity("e1", {"tenant": ["acme", "globex"]})
    subgraph = Subgraph(entities=[e1], relations=[])
    _apply_filters(subgraph, {"tenant": ["acme"]})
    assert len(subgraph.entities) == 1
```

- [ ] **Step 2: Esegui per verificare che falliscano**

```bash
uv run pytest tests/unit/test_retrieval_filter.py -v
```

Atteso: `ImportError` — `_normalize_filters` e `_apply_filters` non esistono.

- [ ] **Step 3: Aggiungi `_normalize_filters` e `_apply_filters` in `mnemosine/retrieval/pipeline.py`**

Aggiungi dopo gli import, prima di `_enrich_incomplete_entities`:

```python
def _normalize_filters(
    filters: dict[str, str | list[str]],
) -> dict[str, list[str]]:
    """Normalize filter values to lists of strings.

    Args:
        filters: Dict from QueryOptions where values may be str or list[str].

    Returns:
        Dict with all values as list[str].
    """
    return {k: [v] if isinstance(v, str) else list(v) for k, v in filters.items()}


def _apply_filters(subgraph: Subgraph, filters: dict[str, list[str]]) -> None:
    """Remove entities and relations that don't match the filters (in-place).

    Semantics: OR between values for each key, AND between keys.
    An entity with a missing key always fails the filter.
    Relations referencing removed entities are also removed.

    Args:
        subgraph: Subgraph to filter in place.
        filters: Normalized filters (all values are list[str]).
    """
    if not filters:
        return

    def passes(entity: SubgraphEntity) -> bool:
        for key, values in filters.items():
            prop_val = entity.properties.get(key)
            if prop_val is None:
                return False
            stored = prop_val if isinstance(prop_val, list) else [prop_val]
            if not any(v in stored for v in values):
                return False
        return True

    kept_ids = {e.id for e in subgraph.entities if passes(e)}
    subgraph.entities[:] = [e for e in subgraph.entities if e.id in kept_ids]
    subgraph.relations[:] = [
        r for r in subgraph.relations
        if r.from_id in kept_ids and r.to_id in kept_ids
    ]
```

- [ ] **Step 4: Esegui i test del filtro**

```bash
uv run pytest tests/unit/test_retrieval_filter.py -v
```

Atteso: tutti passano.

- [ ] **Step 5: Aggiorna `mnemosine/retrieval/seeder.py`**

```python
from __future__ import annotations

from mnemosine.db.vector import vector_search
from mnemosine.retrieval.formatters.base import SubgraphEntity


async def get_seed_entities(
    graph_id: str,
    query_embedding: list[float],
    top_k: int = 10,
    filters: dict[str, list[str]] | None = None,
) -> list[SubgraphEntity]:
    """Find the top-k most semantically similar entities to use as retrieval seeds.

    Args:
        graph_id: UUID string of the knowledge graph.
        query_embedding: Embedding of the query.
        top_k: Number of seed entities to return.
        filters: Optional metadata filters applied at the SQL level.

    Returns:
        List of SubgraphEntity objects ranked by similarity.
    """
    rows = await vector_search(graph_id, query_embedding, top_k=top_k, filters=filters)
    return [
        SubgraphEntity(
            id=str(r["entity_id"]),
            name=str(r["entity_name"]),
            class_=str(r["entity_class"]),
            properties={},
        )
        for r in rows
    ]
```

- [ ] **Step 6: Aggiorna `mnemosine/retrieval/pipeline.py` — integra filters in `run_retrieval`**

Modifica `run_retrieval` per:
1. Normalizzare i filters
2. Passarli a `get_seed_entities`
3. Applicare il post-filter dopo `_enrich_incomplete_entities`

```python
async def run_retrieval(
    graph_id: str,
    request: QueryRequest,
    llm_config_dict: dict[str, object],
) -> QueryResponse:
    """Execute the full retrieval pipeline for a query.

    Steps: embed query → seed entities (with optional filter) → strategy →
    enrich → post-filter → format → (optionally) generate answer.

    Args:
        graph_id: UUID string of the knowledge graph.
        request: Query parameters including strategy, options, and output format.
        llm_config_dict: LLMConfig serialised as a dict.

    Returns:
        QueryResponse with formatted subgraph and optional generated answer.
    """
    llm_config = LLMConfig.model_validate(llm_config_dict)
    client = LLMClient(llm_config)

    query_embedding = await client.embed(request.query)

    normalized_filters = _normalize_filters(request.options.filters)
    seeds = await get_seed_entities(
        graph_id,
        query_embedding,
        top_k=request.options.top_k,
        filters=normalized_filters or None,
    )

    strategy_cls = _get_strategy(request.strategy)
    strategy = strategy_cls()
    subgraph: Subgraph = await strategy.retrieve(
        graph_id=graph_id,
        seed_entities=seeds,
        max_hops=request.options.max_hops,
        query_embedding=query_embedding,
        top_k=request.options.top_k,
    )
    await _enrich_incomplete_entities(graph_id, subgraph)
    _apply_filters(subgraph, normalized_filters)

    formatted = formatter_registry.format(request.output_format, subgraph)

    answer: str | None = None
    if request.generate:
        subgraph_text = formatted if isinstance(formatted, str) else str(formatted)
        prompt = (
            f"Usa il seguente knowledge graph per rispondere alla domanda.\n\n"
            f"Knowledge graph:\n{subgraph_text}\n\n"
            f"Domanda: {request.query}"
        )
        cfg = llm_config.extraction
        completion = await litellm.acompletion(
            model=cfg.model,
            api_key=cfg.api_key,
            api_base=cfg.base_url,
            messages=[{"role": "user", "content": prompt}],
        )
        answer = str(completion.choices[0].message.content)

    logger.info(
        "retrieval.done",
        graph_id=graph_id,
        strategy=request.strategy,
        entities=len(subgraph.entities),
    )

    return QueryResponse(
        answer=answer,
        subgraph=formatted,
        sources=[e.id for e in subgraph.entities],
    )
```

- [ ] **Step 7: Aggiorna `tests/unit/test_retrieval_pipeline.py` — aggiungi test per filtro in run_retrieval**

Aggiungi in fondo:

```python
@pytest.mark.asyncio
async def test_run_retrieval_applies_filter_to_subgraph() -> None:
    """Entities not matching filters are removed from sources."""
    e_acme = SubgraphEntity(id="e1", name="A", class_="T", properties={"tenant": ["acme"]})
    e_globex = SubgraphEntity(id="e2", name="B", class_="T", properties={"tenant": ["globex"]})
    mock_subgraph = Subgraph(entities=[e_acme, e_globex], relations=[])

    with (
        patch("mnemosine.retrieval.pipeline.LLMClient") as mock_llm_cls,
        patch(
            "mnemosine.retrieval.pipeline.get_seed_entities",
            new_callable=AsyncMock,
            return_value=[e_acme, e_globex],
        ),
        patch("mnemosine.retrieval.pipeline.HybridStrategy") as mock_strat_cls,
        patch(
            "mnemosine.retrieval.pipeline.fetch_nodes_by_ids",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch("litellm.acompletion", new_callable=AsyncMock) as mock_completion,
    ):
        mock_strat = AsyncMock()
        mock_strat.retrieve = AsyncMock(return_value=mock_subgraph)
        mock_strat_cls.return_value = mock_strat

        mock_llm = AsyncMock()
        mock_llm.embed.return_value = [0.1] * 10
        mock_llm_cls.return_value = mock_llm

        mock_response = MagicMock()
        mock_response.choices[0].message.content = "risposta"
        mock_completion.return_value = mock_response

        from mnemosine.retrieval.pipeline import run_retrieval
        from mnemosine.models.query import QueryRequest, QueryOptions

        req = QueryRequest(
            query="chi è Mario?",
            strategy="hybrid",
            options=QueryOptions(filters={"tenant": "acme"}),
        )
        response = await run_retrieval(
            graph_id="test-uuid",
            request=req,
            llm_config_dict={
                "extraction": {"provider": "openai", "base_url": "http://x", "model": "gpt-4o-mini", "api_key": "k"},
                "embedding": {"provider": "openai", "base_url": "http://x", "model": "text-embedding-3-small", "api_key": "k"},
            },
        )

    # Only the "acme" entity should survive the filter
    assert response.sources == ["e1"]
```

- [ ] **Step 8: Esegui tutti i test di retrieval**

```bash
uv run pytest tests/unit/test_retrieval_filter.py tests/unit/test_retrieval_pipeline.py tests/unit/test_seeder.py -v
```

Atteso: tutti passano.

- [ ] **Step 9: Esegui l'intera suite unit**

```bash
uv run pytest tests/unit/ -v
```

Atteso: tutti i test passano.

- [ ] **Step 10: Lint**

```bash
task lint
```

- [ ] **Step 11: Commit**

```bash
git add mnemosine/retrieval/pipeline.py mnemosine/retrieval/seeder.py \
        mnemosine/models/query.py \
        tests/unit/test_retrieval_filter.py tests/unit/test_retrieval_pipeline.py \
        tests/unit/test_models.py
git commit -m "feat: add property filters to retrieval pipeline (seed + post-filter)"
```

---

## Verifica finale

- [ ] **Esegui tutti i test unit**

```bash
uv run pytest tests/unit/ -v
```

Atteso: zero failures.

- [ ] **Esegui lint completo**

```bash
task lint
```

Atteso: zero errori ruff e mypy.
