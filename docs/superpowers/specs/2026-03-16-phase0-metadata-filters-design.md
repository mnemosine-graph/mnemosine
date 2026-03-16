# Mnemosine — Phase 0: Metadata Ingestion & Property Filters

**Data:** 2026-03-16
**Stato:** Approvato

---

## 1. Obiettivo

Implementare due feature strettamente correlate:

1. **Metadata ingestion**: i metadata passati a `POST /ingest` diventano properties di tutti i nodi estratti dal job.
2. **Filtro per properties nelle query**: `POST /query` accetta un campo `filters` che restringe i seed entities e il subgraph finale alle entità che possiedono le properties specificate.

Caso d'uso primario: isolamento multi-tenant — entità che appartengono a più tenant, query che restituiscono solo entità del tenant chiamante.

---

## 2. Normalizzazione dei metadata

Tutti i valori metadata sono normalizzati ad array al momento dell'ingestion, indipendentemente dal tipo in input:

```
{ "tenant": "acme" }               →  { "tenant": ["acme"] }
{ "tenant": ["acme", "globex"] }   →  invariato
{ "source": "doc-123" }            →  { "source": ["doc-123"] }
```

Questa normalizzazione rende il filtro uniforme: sempre array containment, senza casistica scalare/array.

**Convention:** le chiavi metadata devono essere scelte per non collidere con i property name definiti nell'ontologia. In caso di collisione, il valore metadata sovrascrive quello estratto dall'LLM (il chiamante conosce meglio la provenienza del dato).

---

## 3. Storage

### 3.1 AGE — nodi del grafo

I metadata normalizzati vengono mergiati nelle properties dei nodi AGE al momento della scrittura. Le properties di un nodo diventano:

```python
props = {
    "id": entity.id,
    "name": entity.name,
    "_description": entity.description,
    **entity.properties,   # properties estratte dall'LLM
    **metadata,            # metadata del job (vince in caso di collisione)
}
```

AGE supporta natively i valori array nelle properties dei nodi.

### 3.2 `node_embeddings` — colonna `metadata JSONB`

Una nuova colonna `metadata JSONB NOT NULL DEFAULT '{}'` viene aggiunta a `mnemosine_mgmt.node_embeddings`, con un indice GIN per le query di containment.

I metadata vengono scritti durante `upsert_embedding` (nuovo parametro `metadata`). Sono separati dalle properties semantiche perché:
- L'uso principale è il filtro per provenienza (tenant, source), non la ricerca semantica
- Il GIN index è più efficiente su una colonna dedicata

---

## 4. API

### 4.1 `POST /graphs/{graph_id}/ingest`

Il campo `metadata` (già presente come form field JSON string) viene validato con il tipo:

```python
dict[str, str | list[str]]
```

Dopo il parse, i valori vengono normalizzati ad array prima di essere passati alla pipeline.

### 4.2 `QueryOptions`

```python
class QueryOptions(BaseModel):
    max_hops: int = 2
    top_k: int = 10
    context_budget: int = 4000
    filters: dict[str, str | list[str]] = {}
```

**Semantica del filtro:**
- Per ogni chiave, l'entità è inclusa se almeno uno dei valori del filtro è contenuto nell'array della property corrispondente (OR tra i valori).
- Più chiavi nel filtro sono in AND tra loro.

Esempio:
```json
{
  "filters": { "tenant": ["acme", "globex"], "source": "doc-123" }
}
```
→ entità con `(tenant contiene "acme" OR "globex") AND (source contiene "doc-123")`.

---

## 5. Data flow

### 5.1 Ingestion

```
POST /ingest
  1. routers/ingest.py
       - parse metadata (JSON string → dict)
       - validazione Pydantic: dict[str, str | list[str]]
       - normalizzazione: tutti i valori → list[str]
       - passa metadata a ingest_task.delay(graph_id, text, llm_config, job_id, metadata)

  2. ingestion/pipeline.py — run_ingestion(graph_id, text, llm_config_dict, metadata)
       - per ogni entità: props = {**entity.properties, **metadata}
       - passa metadata a upsert_embedding(...)

  3. db/vector.py — upsert_embedding(..., metadata)
       - scrive metadata nella colonna metadata JSONB
```

### 5.2 Query con filtro

```
POST /graphs/{id}/query  (con options.filters non vuoto)
  1. retrieval/pipeline.py — run_retrieval
       - passa filters a get_seed_entities(graph_id, embedding, top_k, filters)
       - dopo _enrich_incomplete_entities: post-filter subgraph.entities

  2. retrieval/seeder.py — get_seed_entities(..., filters)
       - passa filters a vector_search(graph_id, embedding, top_k, filters)

  3. db/vector.py — build_search_query(..., filters)
       - aggiunge clausole WHERE sulla colonna metadata:
         AND (metadata->'tenant' @> '["acme"]' OR metadata->'tenant' @> '["globex"]')
         AND metadata->'source' @> '["doc-123"]'

  4. retrieval/pipeline.py — post-filter
       - per ogni entità nel subgraph: verifica che entity.properties
         soddisfi tutti i criteri del filtro (OR per valori, AND per chiavi)
       - rimuove dal subgraph le entità che non passano
```

---

## 6. Migration DB

**File:** `mnemosine/db/migrations/005_add_metadata_to_embeddings.sql`

```sql
ALTER TABLE mnemosine_mgmt.node_embeddings
    ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}';

CREATE INDEX IF NOT EXISTS node_embeddings_metadata_gin
    ON mnemosine_mgmt.node_embeddings USING gin(metadata);
```

---

## 7. File coinvolti

| File | Modifica |
|------|----------|
| `mnemosine/db/migrations/005_add_metadata_to_embeddings.sql` | nuovo — aggiunge colonna + indice |
| `mnemosine/db/vector.py` | `upsert_embedding` + `build_search_query` / `vector_search` |
| `mnemosine/api/routers/ingest.py` | parse + normalizzazione metadata, passa a ingest_task |
| `mnemosine/ingestion/pipeline.py` | `run_ingestion` + `ingest_task` ricevono metadata |
| `mnemosine/models/query.py` | `QueryOptions.filters` |
| `mnemosine/retrieval/seeder.py` | passa filters a vector_search |
| `mnemosine/retrieval/pipeline.py` | passa filters a seeder, post-filter subgraph |

**File non toccati:** strategie di retrieval, formatter, AGE helpers, auth, config.

---

## 8. Testing

**Unit test:**
- `tests/unit/test_vector.py`: `build_search_query` con filtri singoli, multipli, vuoti
- `tests/unit/test_ingest_metadata.py`: normalizzazione metadata, merge nelle props
- `tests/unit/test_retrieval_filter.py`: post-filter del subgraph

**Integration test:**
- `tests/integration/test_ingestion.py`: ingestion con metadata, verifica properties su nodo AGE e riga node_embeddings
- `tests/integration/test_query.py`: query con filters, verifica che solo entità del tenant corretto vengano restituite
