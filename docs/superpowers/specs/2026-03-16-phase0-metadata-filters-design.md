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

Tutti i valori metadata sono normalizzati ad array al momento dell'ingestion e della query, indipendentemente dal tipo in input:

```
{ "tenant": "acme" }               →  { "tenant": ["acme"] }
{ "tenant": ["acme", "globex"] }   →  invariato
{ "source": "doc-123" }            →  { "source": ["doc-123"] }
```

Questa normalizzazione rende il filtro uniforme: sempre array containment, senza casistica scalare/array.

**Convention:** le chiavi metadata devono essere scelte per non collidere con i property name definiti nell'ontologia. In caso di collisione, il valore metadata sovrascrive quello estratto dall'LLM (il chiamante conosce meglio la provenienza del dato).

**Chiavi riservate (vietate come metadata key):** `"id"`, `"name"`, `"_description"`. Queste chiavi vengono strippate da `entity.properties` durante `_enrich_incomplete_entities` (per `id` e `name`) o sono strutturali del nodo. Usarle come metadata causerebbe fallimenti silenziosi del post-filter. La validazione in `ingest.py` deve rifiutare metadata con queste chiavi con HTTP 422: `detail: "metadata key '{key}' is reserved"`.

**Edge case:** se `metadata` è un dict vuoto `{}`, nessuna property viene aggiunta ai nodi e il campo `metadata` su `node_embeddings` resta `{}`. `filters: {}` equivale a nessun filtro — nessuna clausola WHERE aggiuntiva, nessun post-filter.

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

I metadata vengono scritti durante `upsert_embedding` (nuovo parametro `metadata: dict[str, list[str]]`). Separati dalle properties semantiche perché:
- L'uso principale è il filtro per provenienza (tenant, source), non la ricerca semantica
- Il GIN index è più efficiente su una colonna dedicata

**`upsert_embedding` — merge dei metadata:** poiché un'entità può essere ingerita da più job con metadata diversi (es. job del tenant A poi del tenant B), il `DO UPDATE SET metadata = EXCLUDED.metadata` semplice causerebbe la perdita dei metadata del job precedente.

La strategia corretta è **array-union per chiave**: per ogni chiave, il valore risultante è l'unione (deduplicata) degli array del job precedente e di quello nuovo.

Implementazione: merge applicativo in `upsert_embedding` prima della INSERT:

```python
existing_row = await fetch_one(
    "SELECT metadata FROM mnemosine_mgmt.node_embeddings WHERE graph_id=$1 AND entity_id=$2",
    graph_id, entity_id
)
existing_meta: dict[str, list[str]] = existing_row["metadata"] if existing_row else {}
merged_meta = _merge_metadata(existing_meta, metadata)
# poi INSERT ... ON CONFLICT DO UPDATE SET metadata = $merged_meta
```

Helper `_merge_metadata(old, new) -> dict[str, list[str]]`:
- per ogni chiave presente in `old` o `new`, l'array risultante è `list(dict.fromkeys(old.get(k, []) + new.get(k, [])))` (unione preservando ordine, senza duplicati)

Questo approccio è semplice e testabile. Nota: ha un potenziale race condition se due job paralleli ingeriscono la stessa entità contemporaneamente, accettabile per Phase 0 (i job Celery sono tipicamente sequenziali per graph).

---

## 4. API

### 4.1 `POST /graphs/{graph_id}/ingest`

Il campo `metadata` (form field JSON string, già presente ma attualmente ignorato) viene ora parsato e validato. La validazione deve avvenire **prima** di qualsiasi scrittura su DB (prima del `INSERT INTO ingestion_jobs` a riga 80 di `ingest.py`), altrimenti un errore 422 lascerebbe un record job orfano nella tabella.

Comportamento errori:

- JSON malformato → HTTP 422 con `detail: "metadata must be a valid JSON object"`
- Valore parsato non è un dict → HTTP 422 con `detail: "metadata must be a JSON object"`
- Un valore del dict non è `str` né `list[str]` → HTTP 422 con `detail: "metadata values must be strings or arrays of strings"`
- Una chiave è `"id"`, `"name"` o `"_description"` → HTTP 422 con `detail: "metadata key '{key}' is reserved"`

Dopo la validazione, i valori vengono normalizzati ad array (`dict[str, list[str]]`) prima di essere passati alla pipeline.

**Call site in `ingest.py` da aggiornare:** la chiamata `ingest_task.delay(graph_id, text, dict(llm_config), job_id)` diventa `ingest_task.delay(graph_id, text, dict(llm_config), job_id, metadata)`. `metadata` è `dict[str, list[str]]`, serializzabile in JSON (formato default Celery).

### 4.2 `QueryOptions`

```python
class QueryOptions(BaseModel):
    max_hops: int = 2
    top_k: int = 10
    context_budget: int = 4000
    filters: dict[str, str | list[str]] = Field(default_factory=dict)
```

`Field(default_factory=dict)` è coerente con lo stile del progetto (vedi `QueryRequest.options`).

**Validazione Pydantic:** se un valore di `filters` non è `str` né `list[str]` (es. un intero), Pydantic v2 solleva `ValidationError` → FastAPI restituisce HTTP 422 automaticamente. Non serve validazione manuale aggiuntiva nel pipeline.

**Semantica del filtro:**
- Per ogni chiave, l'entità è inclusa se almeno uno dei valori del filtro è contenuto nell'array della property corrispondente (OR tra i valori).
- Più chiavi nel filtro sono in AND tra loro.
- `filters: {}` equivale a nessun filtro.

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
       - parse metadata (JSON string → dict), gestione errori 422
       - normalizzazione: tutti i valori → list[str]
       - ingest_task.delay(graph_id, text, dict(llm_config), job_id, metadata)

  2. ingestion/pipeline.py
     Firma aggiornata:
       ingest_task(self, graph_id, text, llm_config_dict, job_id, metadata=None)
       run_ingestion(graph_id, text, llm_config_dict, metadata=None)

     Compatibilità retroattiva: il default metadata=None è trattato come {} internamente.
     Questo garantisce che task già in coda in Redis (senza il 5° argomento) non falliscano.

       - aggiorna il blocco props (righe 93-98 di pipeline.py):
           props = {
               "id": entity.id,
               "name": entity.name,
               "_description": entity.description,
               **entity.properties,
               **(metadata or {}),   # ← aggiunto
           }
         Questa modifica scrive i metadata nel nodo AGE.
       - separatamente, passa metadata a upsert_embedding (scrittura su node_embeddings):
           upsert_embedding(..., metadata=metadata or {})

  3. db/vector.py — upsert_embedding(..., metadata: dict[str, list[str]])
       - fetch existing metadata per (graph_id, entity_id)
       - merged_meta = _merge_metadata(existing_meta, metadata)  # array-union per chiave
       - INSERT ... ON CONFLICT DO UPDATE SET metadata = $merged_meta
         (vedi sezione 3.2 per il dettaglio del merge)
```

### 5.2 Query con filtro

```
POST /graphs/{id}/query  (con options.filters non vuoto)
  1. retrieval/pipeline.py — run_retrieval
       - normalizza filters: per ogni valore str → [str] (dict[str, list[str]])
       - passa filters normalizzati a get_seed_entities(graph_id, embedding, top_k, filters)
       - dopo _enrich_incomplete_entities: post-filter entities + relations

  2. retrieval/seeder.py — get_seed_entities(..., filters: dict[str, list[str]] | None = None)
       - passa filters a vector_search(graph_id, embedding, top_k, filters)

  3. db/vector.py — build_search_query(..., filters: dict[str, list[str]] | None = None)
       - se filters è None o vuoto: query invariata
       - per ogni key/values nel filtro:
         - la chiave viene validata (solo caratteri alfanumerici e underscore)
           per prevenire SQL injection (le chiavi non possono essere parametrizzate
           come bound parameters in PostgreSQL)
         - i valori sono passati come bound parameters ($4, $5, ...) NON interpolati

       Struttura SQL generata (esempio con 2 tenant e 1 source):
         AND (metadata->$4::text @> $5::jsonb OR metadata->$4::text @> $6::jsonb)
         AND metadata->$7::text @> $8::jsonb

       dove $4='tenant', $5='["acme"]', $6='["globex"]', $7='source', $8='["doc-123"]'

       Nota: `metadata->$N::text` usa il cast esplicito `::text` per disambiguare
       dall'operatore `jsonb -> integer` e garantire la corretta inferenza di tipo
       da parte di asyncpg. I valori JSONB sono stringhe JSON serializzate (es. '["acme"]')
       passate come bound parameter e castati con `::jsonb` lato SQL.

  4. retrieval/pipeline.py — post-filter (applicato dopo _enrich_incomplete_entities)
       - per ogni entità in subgraph.entities: verifica che entity.properties
         soddisfi tutti i criteri del filtro (OR per valori, AND per chiavi)
       - rimuove le entità che non passano da subgraph.entities
       - rimuove da subgraph.relations gli edge che referenziano
         from_id o to_id di entità rimosse (evita relations dangling)
```

**Nota:** il field del Subgraph si chiama `relations` (non `edges`) — usare `subgraph.relations` nel codice.

### 5.3 Nota su `_enrich_incomplete_entities` e post-filter

Il seeder (`seeder.py`) produce entità con `class_` già popolata (da `entity_class` della riga `node_embeddings`) ma `properties={}`. La guard in `_enrich_incomplete_entities` è:

```python
incomplete_ids = [e.id for e in subgraph.entities if not e.class_ or not e.properties]
```

Poiché `properties={}` è falsy, la condizione `not e.properties` è `True` per tutti i seed, quindi tutti passano per l'arricchimento AGE anche se `class_` è già impostata. L'arricchimento scrive in `entity.properties` le properties reali del nodo AGE, inclusi i metadata. Questo è il comportamento corretto e necessario per il post-filter.

**Implicazione per il post-filter:** leggere sempre da `entity.properties` **dopo** `_enrich_incomplete_entities`. Non aggiungere ottimizzazioni che saltino l'arricchimento basandosi solo su `class_` già impostata — interromperebbe il post-filter.

**Edge case — entità pre-esistenti senza metadata:** un'entità ingerita prima dell'introduzione di questa feature non ha chiavi metadata in AGE. Il `post-filter` che cerca `entity.properties.get("tenant")` riceverà `None`. Comportamento atteso: l'entità **non passa il filtro** (assenza del valore equivale a non soddisfare il criterio).

---

## 6. Migration DB

Prima di creare il file, verificare il contenuto attuale di `mnemosine/db/migrations/` per determinare il numero sequenziale corretto. Attualmente il numero più alto sembra essere `004` (`004_add_file_name.sql`), quindi il prossimo è `005`, ma confermare guardando la directory.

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
| `mnemosine/db/migrations/005_add_metadata_to_embeddings.sql` | nuovo — aggiunge colonna + indice GIN |
| `mnemosine/db/vector.py` | `upsert_embedding` (param + ON CONFLICT) + `build_search_query` / `vector_search` (param + WHERE con bound params, validazione chiavi) |
| `mnemosine/api/routers/ingest.py` | parse + validazione + normalizzazione metadata, aggiorna call site `ingest_task.delay` |
| `mnemosine/ingestion/pipeline.py` | `run_ingestion` + `ingest_task` ricevono `metadata=None`, trattano None come `{}` |
| `mnemosine/models/query.py` | `QueryOptions.filters` con `Field(default_factory=dict)` |
| `mnemosine/retrieval/seeder.py` | `get_seed_entities` riceve `filters=None`, passa a `vector_search` |
| `mnemosine/retrieval/pipeline.py` | normalizza filters, passa a seeder, post-filter `subgraph.entities` + `subgraph.relations` |

**File non toccati:** strategie di retrieval, formatter, AGE helpers, auth, config.

---

## 8. Testing

**Unit test:**
- `tests/unit/test_vector.py`: `build_search_query` con filtri singoli, multipli, vuoti; verifica che i valori siano bound parameters e non interpolati; verifica validazione chiavi (caratteri non validi → errore)
- `tests/unit/test_ingest_metadata.py`: normalizzazione metadata (scalare → array, array invariato, dict vuoto), merge nelle props (precedenza metadata su LLM), errori 422 (JSON malformato, tipo errato, chiave riservata), metadata=None trattato come `{}`
- `tests/unit/test_retrieval_filter.py`: post-filter entities, rimozione `subgraph.relations` dangling, filtro vuoto (noop)

**Integration test:**
- `tests/integration/test_ingestion.py`: ingestion con metadata, verifica properties su nodo AGE e colonna `metadata` su `node_embeddings`; re-ingestion verifica aggiornamento metadata (ON CONFLICT)
- `tests/integration/test_query.py`: query con filters, verifica che solo entità del tenant corretto vengano restituite; entità multi-tenant incluse con filtro OR; query senza filtro non alterata
