# Mnemosine — Design Document

**Data:** 2026-02-25
**Stato:** Approvato

---

## 1. Descrizione del progetto

Mnemosine è un servizio standalone per la creazione e l'interrogazione di knowledge graph. Espone un'API HTTP e si comporta come un "server di knowledge graph": una singola istanza serve più client, ciascuno con il proprio graph isolato — analogamente a un database server con più database.

Il sistema riceve contenuti testuali, li elabora tramite LLM per estrarre entità e relazioni secondo un'ontologia definita dall'utente, popola un knowledge graph e mette a disposizione API di interrogazione basate su tecniche GraphRAG.

---

## 2. Stack tecnologico

| Layer | Tecnologia |
|---|---|
| API | Python 3.12 + FastAPI |
| Task queue | Celery + Redis (broker + result backend) |
| Graph DB | PostgreSQL 16 + Apache AGE |
| Vector DB | PostgreSQL 16 + pgvector |
| LLM adapter | LiteLLM |
| Auth | API key (header `X-API-Key`) |
| Container | Docker + Docker Compose |

---

## 3. Architettura generale

### Servizi Docker Compose

| Servizio | Ruolo |
|---|---|
| `api` | FastAPI — gestisce HTTP, auth, orchestrazione |
| `worker` | Celery worker — esegue extraction LLM |
| `beat` | Celery beat — task schedulati (futuro) |
| `redis` | Broker Celery + result backend |
| `postgres` | PostgreSQL con AGE + pgvector |

### Modello di isolamento multi-graph

Ogni knowledge graph è identificato da un `graph_id` (UUID):

- **AGE**: un named graph AGE per ogni `graph_id` (`SELECT create_graph('graph_<uuid>')`)
- **pgvector**: tabella condivisa `node_embeddings` con colonna `graph_id` e indice HNSW
- **Schema `mnemosine_mgmt`**: database di gestione con le tabelle `graphs`, `api_keys`, `ingestion_jobs`

### Configurazione LLM per graph

Ogni graph ha la propria configurazione LLM memorizzata in `mnemosine_mgmt.graphs`. Extraction e embedding possono usare modelli diversi:

```json
{
  "extraction": {
    "provider": "openai",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini",
    "api_key": "<encrypted>"
  },
  "embedding": {
    "provider": "openai",
    "base_url": "https://api.openai.com/v1",
    "model": "text-embedding-3-small",
    "api_key": "<encrypted>"
  }
}
```

LiteLLM è usato come layer di astrazione: supporta qualsiasi provider OpenAI-compatible (OpenAI, Ollama, Groq, Azure OpenAI, ecc.) con un'interfaccia unificata, e permette l'aggiunta futura di provider con API diverse (es. Anthropic nativo).

---

## 4. API

### Autenticazione

Tutte le richieste richiedono l'header `X-API-Key`. Le API key sono associate a un singolo knowledge graph.

### Gestione Knowledge Graph

```
POST   /graphs                              → crea un nuovo knowledge graph
GET    /graphs                              → lista dei graph accessibili con l'API key
GET    /graphs/{graph_id}                   → dettaglio (nome, config LLM, statistiche)
DELETE /graphs/{graph_id}                   → elimina graph e tutti i dati

POST   /graphs/{graph_id}/api-keys          → genera una nuova API key
DELETE /graphs/{graph_id}/api-keys/{key}    → revoca una API key
```

### Ontologia

```
PUT  /graphs/{graph_id}/ontology   → carica o aggiorna l'ontologia (YAML)
GET  /graphs/{graph_id}/ontology   → restituisce l'ontologia attiva
```

Il formato ontologia è quello definito in `ontology-format.md`: sezioni `meta`, `classes`, `relations`.

### Ingestion

```
POST /graphs/{graph_id}/ingest     → avvia ingestion di un contenuto
GET  /jobs/{job_id}                → stato del job
```

**Request body** (`POST /ingest`):
```json
{
  "text": "...",
  "metadata": {}
}
```

**Response** (`POST /ingest`):
```json
{ "job_id": "uuid" }
```

**Response** (`GET /jobs/{job_id}`):
```json
{
  "job_id": "uuid",
  "status": "pending | running | completed | failed",
  "created_at": "ISO8601",
  "completed_at": "ISO8601",
  "result": { "entities_created": 12, "relations_created": 8 },
  "error": null
}
```

### Interrogazione

```
POST /graphs/{graph_id}/query
GET  /graphs/{graph_id}/query/formats   → lista formatter disponibili
```

**Request body**:
```json
{
  "query": "stringa in linguaggio naturale",
  "strategy": "hybrid",
  "options": {
    "max_hops": 2,
    "top_k": 10,
    "context_budget": 4000
  },
  "generate": true,
  "output_format": "json"
}
```

Valori `strategy`: `khop`, `hybrid`, `pcst`.

Valori `output_format` built-in: `json`, `dot`, `text`, `markdown`. Il sistema è estendibile tramite un registry di formatter (vedi sezione 7).

**Response**:
```json
{
  "answer": "...",
  "subgraph": "... (formato dipende da output_format)",
  "sources": ["entity_id_1", "entity_id_2"]
}
```

Quando `generate: false`, il campo `answer` è assente e viene restituito solo il subgraph.

### Amministrazione

```
GET /health   → liveness check
GET /ready    → readiness check (verifica DB + Redis)
```

---

## 5. Data flow — Ingestion pipeline

```
POST /graphs/{id}/ingest
  1. Validate request (auth, ontologia presente?)
  2. Persist job → mnemosine_mgmt.ingestion_jobs (status: pending)
  3. Publish Celery task → Redis
  4. Return { job_id }

── Celery worker ──────────────────────────────────────────────────────

  5. Load ontology (da mnemosine_mgmt)
  6. Chunk text
       chunk size: ~600 token, overlap ~10%
       ogni chunk mantiene l'offset nel testo originale

  Per ogni chunk:
  7. Entity seeding
       vector search su pgvector: top-k entità esistenti
       nel graph semanticamente vicine al chunk
       → lista "existing_entities" (id, name, class)

  8. LiteLLM extraction call
       system prompt:
         - istruzioni di estrazione
         - ontologia YAML
         - existing_entities (per riuso id esistenti)
       output atteso: JSON conforme a output.json schema

  9. Validate LLM output (jsonschema)
       entità malformate → scartate con warning nel job log

  10. Entity resolution & merge
        Per ogni entità estratta:
          a) match esatto su id slug → merge proprietà
             (nuovo valore sovrascrive solo se non null)
          b) nessun match su id → embedding similarity vs esistenti
             score > 0.92 → merge come alias
             altrimenti → nuova entità
        Per ogni relazione:
          entrambi gli id devono esistere dopo il merge

  11. Write to AGE
        MERGE su id per entità (evita duplicati)
        MERGE su (from_id, relation, to_id) per edge

  12. Embed & upsert su pgvector
        solo entità nuove o con proprietà aggiornate
        embedding = LiteLLM embed(name + properties summary)

  13. Update job status → completed (o failed con error log)
```

### Gestione errori ingestion

| Scenario | Comportamento |
|---|---|
| LLM ritorna JSON malformato | Retry fino a 3 volte con prompt correttivo, poi chunk saltato con warning |
| Chunk con zero entità estratte | Accettato, warning nel log |
| Errore DB in scrittura | Job `failed`, rollback transazione, messaggio nel job log |
| Timeout LLM | Celery retry automatico (max 3, backoff esponenziale) |

---

## 6. Data flow — Retrieval pipeline

### Flusso comune

```
POST /graphs/{id}/query
  1. Auth + load graph config
  2. Embedding della query → vettore
  3. Vector search su pgvector → top-k seed entities
  4. Strategy routing (khop / hybrid / pcst)
  5. Ranking & pruning al context_budget
       scoring: embedding similarity + degree centrality
       trim token-aware
  6. Formatter → serializza subgraph nel formato richiesto
  7. [se generate: true] LiteLLM generation call
       system: istruzioni + subgraph serializzato
       user: query originale
  8. Return { answer?, subgraph, sources }
```

### Strategy: k-hop traversal

Espansione AGE da seed entities fino a `max_hops` hop. Filtro su relation types definiti nell'ontologia. Pruning dei nodi hub con degree oltre una soglia.

### Strategy: hybrid (default consigliato)

Combina k-hop traversal con un secondo pass di vector search. Ogni nodo viene scorato con:

```
score(n) = α * embedding_similarity(n, query)
         + (1-α) * graph_proximity_score(n, seeds)
```

`α` è configurabile per graph (default 0.5). I risultati dei due pass vengono uniti e reranked.

### Strategy: PCST (Prize-Collecting Steiner Tree)

Ogni nodo riceve un prize proporzionale alla sua embedding similarity con la query. Ogni edge riceve un costo inversamente proporzionale alla rilevanza del tipo di relazione. L'algoritmo PCST approssimato (libreria `pcst_fast`) trova il subgraph connesso che massimizza (prize - cost) sotto un budget di nodi. Garantisce connettività — ottimale per query multi-hop complesse.

---

## 7. Sistema di formatter

I formatter sono classi Python registrate in un registry. Aggiungere un nuovo formato non richiede modifiche al core:

```python
@formatter_registry.register("cypher")
class CypherFormatter(SubgraphFormatter):
    def format(self, subgraph: Subgraph) -> str:
        ...
```

Formatter built-in: `json`, `dot`, `text`, `markdown`.

L'endpoint `GET /graphs/{graph_id}/query/formats` restituisce la lista dei formatter disponibili nell'istanza corrente.

---

## 8. Struttura del progetto

```
mnemosine/
├── docker-compose.yml
├── Dockerfile
├── pyproject.toml
│
├── mnemosine/
│   ├── api/
│   │   ├── main.py              # FastAPI app, middleware auth
│   │   ├── routers/
│   │   │   ├── graphs.py
│   │   │   ├── ontology.py
│   │   │   ├── ingest.py
│   │   │   └── query.py
│   │   └── deps.py              # dependency injection (auth, db)
│   │
│   ├── ingestion/
│   │   ├── pipeline.py          # orchestrazione Celery task
│   │   ├── chunker.py
│   │   ├── extractor.py         # LiteLLM extraction + prompt
│   │   ├── resolver.py          # entity resolution & merge
│   │   └── writer.py            # scrittura AGE + pgvector
│   │
│   ├── retrieval/
│   │   ├── pipeline.py          # routing + ranking
│   │   ├── seeder.py            # vector search → seed entities
│   │   ├── strategies/
│   │   │   ├── base.py
│   │   │   ├── khop.py
│   │   │   ├── hybrid.py
│   │   │   └── pcst.py
│   │   └── formatters/
│   │       ├── registry.py
│   │       ├── json_fmt.py
│   │       ├── dot_fmt.py
│   │       ├── text_fmt.py
│   │       └── markdown_fmt.py
│   │
│   ├── db/
│   │   ├── postgres.py          # connection pool (asyncpg)
│   │   ├── age.py               # helper query AGE/Cypher
│   │   └── vector.py            # helper pgvector search
│   │
│   ├── llm/
│   │   └── client.py            # wrapper LiteLLM
│   │
│   └── models/
│       ├── graph.py             # Pydantic: Graph, ApiKey
│       ├── ontology.py          # Pydantic: Ontology, Class, Relation
│       ├── extraction.py        # Pydantic: ExtractionOutput
│       └── query.py             # Pydantic: QueryRequest, QueryResponse
│
└── tests/
    ├── unit/
    │   ├── test_chunker.py
    │   ├── test_extractor.py    # mock LiteLLM
    │   ├── test_resolver.py
    │   └── test_formatters.py
    └── integration/
        ├── test_ingestion.py    # richiede PostgreSQL + Redis
        └── test_query.py
```

---

## 9. Testing

- **Unit tests**: nessuna dipendenza esterna. Coprono chunker, resolver, formatter, validazione ontologia. LiteLLM mockato con `pytest-mock`.
- **Integration tests**: eseguiti su `docker-compose.test.yml` con PostgreSQL + Redis reali. Coprono il pipeline completo di ingestion e i tre strategy di retrieval con un grafo di fixture.
- **Nessun test con LLM reale in CI**: l'extractor è testato con risposte LLM pre-registrate via `pytest-recording` (VCR cassette).
