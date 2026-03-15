# Mnemosine SaaS — Feature Design

**Data:** 2026-03-15
**Stato:** Approvato

---

## 1. Contesto e obiettivo

Mnemosine è un servizio standalone per knowledge graph su GraphRAG. Questo documento specifica le feature da aggiungere per rendere il prodotto commercializzabile come SaaS, con focus sul target primario: **team tecnici che usano Mnemosine come knowledge layer per agenti AI**.

Il modello di business è BYOK (Bring Your Own API Key) in fase 1, managed LLM con ribaltamento costi token in fase 2.

Differenziatori rispetto a soluzioni come Mem0/Zep: autocontenuto (solo PostgreSQL), open-source, qualità di estrazione tramite ontologie custom.

---

## 2. Agent Integration Layer

### 2.1 MCP Server

Server MCP ufficiale pubblicato come pacchetto open-source. Connettibile al SaaS cloud o self-hostabile.

**Tool esposti:**

| Tool | Descrizione | Min role |
|---|---|---|
| `mnemosine_ingest` | Invia testo + metadata, ritorna `job_id` | `writer` |
| `mnemosine_query` | Query semantica/Cypher, ritorna subgraph + answer | `reader` |
| `mnemosine_job_status` | Polling sullo stato di un job | `writer` (allineato a `GET /jobs/{job_id}` nel design RBAC) |
| `mnemosine_list_graphs` | Proxy 1:1 verso `GET /graphs` — ritorna i graph accessibili alla key configurata | `reader` |

La API key è configurata a livello di server MCP. I permessi dell'agente derivano dal role binding associato alla key (vedi §2.4).

### 2.2 Python SDK

Thin wrapper `mnemosine-py` che aggiunge type safety e retry senza nascondere le API REST.

- `AsyncMnemosinClient` — client asincrono con dataclass tipizzate
- Retry automatico con backoff esponenziale sugli errori transitori (5xx, timeout)
- Nessuna logica di business: 1:1 con le API

### 2.3 LangChain Tool

`MnemosineTool` compatibile con `AgentExecutor` di LangChain.

- **Input schema:** `{ "query": str, "strategy": str = "hybrid", "generate": bool = true }`
- **Output:** stringa — valore del campo `answer` se `generate: true`, altrimenti il subgraph serializzato in `text` format
- **Tool description** (usata dall'agente per decidere quando invocarla): `"Query the Mnemosine knowledge graph to retrieve structured information about [graph description]. Use this tool when you need factual information from the knowledge base."`
  - La `description` è configurabile alla creazione del tool per adattarla al dominio del graph specifico.

### 2.4 API key e permessi per agente

Il modello di autorizzazione esistente (design doc `2026-02-26-auth-rbac-design.md`) usa già **role bindings per-graph**: una API key ottiene permessi su un graph tramite un `RoleBinding(api_key, graph_id, role)`. I ruoli sono `reader`, `writer`, `admin` con permessi fissi nel codice.

Questo modello è sufficiente per il caso d'uso agente senza modifiche al DB:

- Un agente di query riceve una key con role binding `reader` sul graph target
- Una pipeline di ingestion riceve una key con role binding `writer`
- La stessa key può essere `reader` su graph A e `writer` su graph B

**Permessi per ruolo** (già implementati, riportati qui per riferimento — allineati a `ROLE_PERMISSIONS` in `deps.py`):

| Ruolo | Permission token |
|---|---|
| `reader` | `read` |
| `writer` | `read`, `write` |
| `admin` | `read`, `write`, `admin` |

**Workflow creazione key per agente** (API già esistenti, protette da Master Key):
1. `POST /api-keys` `{ "name": "agent-prod-read" }` → crea la key
2. `POST /role-bindings` `{ "api_key": "...", "graph_id": "...", "role": "reader" }` → assegna il ruolo

Nessun nuovo endpoint necessario per questa feature.

### 2.5 Webhooks

Notifiche push su eventi del graph verso un endpoint HTTPS configurato dall'utente.

**Nuovi endpoint** (protetti da API key con permesso `write`):

```
POST   /graphs/{graph_id}/webhooks            → registra webhook
GET    /graphs/{graph_id}/webhooks            → lista webhook attivi
DELETE /graphs/{graph_id}/webhooks/{id}       → rimuove webhook
```

**Request body** (`POST`):
```json
{
  "url": "https://...",
  "events": ["job.completed", "job.failed", "review.requested"],
  "secret": "stringa per firma HMAC (opzionale)"
}
```

**Eventi:**

| Evento | Trigger |
|---|---|
| `job.completed` | Job di ingestion completato (vedi §4.1 per semantica con review queue) |
| `job.failed` | Job di ingestion fallito |
| `review.requested` | Job completato con almeno un item in coda di revisione |

Ogni notifica include l'header `X-Mnemosine-Signature: sha256=<hmac>` calcolato sul body JSON con il `secret` configurato. Retry automatico con backoff (max 5 tentativi, poi webhook marcato `failing`).

---

## 3. Extraction Quality

### 3.1 Ontology Playground

Ambiente di test per validare un'ontologia su testo campione **senza effetti collaterali** sul graph.

**Endpoint:** `POST /graphs/{graph_id}/ontology/test` — richiede permesso `write`

**Request:**
```json
{
  "text": "testo campione...",
  "ontology": { ... }
}
```

Limite: `text` max 50.000 caratteri (~12.000 token). Se superato → `413 Request Entity Too Large` con body `{ "error": "text_too_long", "max_chars": 50000 }`.

**Response:**
```json
{
  "entities": [
    { "id": "...", "name": "...", "class": "...", "properties": {}, "confidence": 0.92 }
  ],
  "relations": [
    { "from_id": "...", "to_id": "...", "relation": "...", "confidence": 0.78 }
  ],
  "discarded": [
    { "raw": {...}, "reason": "unknown_class" }
  ],
  "warnings": ["chunk 2: 0 entities extracted"],
  "chunks_processed": 3
}
```

L'admin UI espone il playground come schermata dedicata: l'utente incolla testo, seleziona ontologia (esistente o nuova bozza), vede il risultato. Supporta diff view tra due versioni dell'ontologia sullo stesso testo.

### 3.2 Confidence Scores

Il prompt di extraction viene esteso per richiedere un campo `confidence` per ogni entità e relazione estratta.

**Aggiornamento `ExtractionOutput` JSON schema** (output atteso dal LLM):

```json
{
  "entities": [
    {
      "id": "slug",
      "name": "Nome",
      "class": "Person",
      "properties": {},
      "confidence": 0.92
    }
  ],
  "relations": [
    {
      "from_id": "slug-a",
      "to_id": "slug-b",
      "relation": "KNOWS",
      "properties": {},
      "confidence": 0.75
    }
  ]
}
```

- `confidence`: float 0.0–1.0, **opzionale** nel JSON LLM. Se assente o non parsabile → default `1.0`
- Il modello Pydantic `ExtractionEntity` e `ExtractionRelation` aggiungono `confidence: float = 1.0`
- Persistito come property `_confidence` su ogni nodo/edge in AGE
- Incluso nei risultati `output_format: json`
- Filtro opzionale nelle query: `"options": { "min_confidence": 0.7 }`. Se il filtro produce un subgraph vuoto → risposta `200` con `subgraph` vuoto e `sources: []`. Il campo `answer` è assente se `generate: true` e il subgraph è vuoto.
- Nota: il confidence self-reported dal LLM ha calibrazione variabile per modello. La soglia `0.6` è un default conservativo — si consiglia di calibrarla empiricamente per modello dopo un primo batch di ingestion.

---

## 4. Human Review Queue

Meccanismo per intercettare estrazioni a bassa confidence prima che entrino nel graph.

### 4.1 Schema DB

Nuova tabella `mnemosine_mgmt.review_queue` (migration 00N):

```sql
CREATE TABLE IF NOT EXISTS mnemosine_mgmt.review_queue (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    graph_id     UUID NOT NULL REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    job_id       UUID NOT NULL REFERENCES mnemosine_mgmt.ingestion_jobs(id) ON DELETE CASCADE,
    item_type    TEXT NOT NULL CHECK (item_type IN ('entity', 'relation')),
    payload      JSONB NOT NULL,        -- entità o relazione estratta (include confidence, _extraction_note)
    chunk_text   TEXT NOT NULL,         -- testo del chunk sorgente
    confidence   FLOAT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    reviewed_at  TIMESTAMPTZ,
    reviewed_by  TEXT REFERENCES mnemosine_mgmt.api_keys(key) ON DELETE SET NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS review_queue_graph_id_idx ON mnemosine_mgmt.review_queue (graph_id);
CREATE INDEX IF NOT EXISTS review_queue_job_id_idx   ON mnemosine_mgmt.review_queue (job_id);
CREATE INDEX IF NOT EXISTS review_queue_status_idx   ON mnemosine_mgmt.review_queue (status);
```

### 4.2 Flusso

1. Al termine di ogni chunk, gli item con `confidence < threshold` vengono salvati in `review_queue` (status `pending`) invece di essere scritti nel graph
2. **Semantica `job.completed`**: il job è `completed` quando l'elaborazione è terminata — indipendentemente dagli item in review. Il campo `result` riporta solo gli item effettivamente scritti: `{ "entities_created": N, "relations_created": M, "review_pending": K }`. Gli item in review non bloccano il job. Il webhook `job.completed` viene fired. Se `K > 0`, viene fired anche `review.requested`.
3. Il reviewer approva / scarta / edita i pending dall'admin UI o via API
4. All'approvazione, l'item viene scritto nel graph con le stesse regole di merge standard

### 4.3 Configurazione

Soglia configurabile per graph come nuovo campo in `llm_config`:
```json
{ "review_confidence_threshold": 0.6 }
```

Valore `0.0` = review queue disabilitata (tutto scritto direttamente). Default: `0.6`.

### 4.4 API

Richiede permesso `write`:

```
GET    /graphs/{graph_id}/review                   → lista item pending (paginata)
POST   /graphs/{graph_id}/review/{id}/approve      → approva → scrive nel graph
POST   /graphs/{graph_id}/review/{id}/reject       → scarta
POST   /graphs/{graph_id}/review/{id}/edit         → modifica e approva → scrive nel graph
POST   /graphs/{graph_id}/review/bulk-approve      → approva una lista di id
POST   /graphs/{graph_id}/review/bulk-reject       → scarta una lista di id
```

**Request body — `edit`:**

Per item di tipo `entity`:
```json
{
  "name": "Nome corretto",
  "class": "ClassName",
  "properties": { "key": "value" }
}
```

Per item di tipo `relation`:
```json
{
  "relation": "RELATION_TYPE",
  "properties": { "key": "value" }
}
```

Solo i campi presenti nel body vengono aggiornati (patch semantics). `from_id` e `to_id` di una relazione non sono modificabili.

**Request body — `bulk-approve` / `bulk-reject`:**
```json
{ "ids": ["uuid1", "uuid2", ...] }
```

**Semantica bulk — best-effort:** ogni item è processato indipendentemente. La response riporta il risultato per ID:
```json
{
  "processed": ["uuid1"],
  "skipped": [{ "id": "uuid2", "reason": "already_approved" }],
  "not_found": ["uuid3"]
}
```
Non è transazionale — gli item processati con successo non vengono rollbackati se altri falliscono.

Ogni item include nel `GET`: `id`, `item_type`, `payload`, `chunk_text`, `confidence`, `status`, `created_at`, `reviewed_at`, `reviewed_by`.

---

## 5. Query Observability

### 5.1 Query Log

Nuova tabella `mnemosine_mgmt.query_log` (migration 00N+1):

```sql
CREATE TABLE IF NOT EXISTS mnemosine_mgmt.query_log (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    graph_id          UUID NOT NULL REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    query_text        TEXT NOT NULL,
    strategy          TEXT NOT NULL,
    latency_ms        INTEGER NOT NULL,
    embedding_tokens  INTEGER NOT NULL DEFAULT 0,
    generation_tokens INTEGER NOT NULL DEFAULT 0,
    entities_returned INTEGER NOT NULL DEFAULT 0,
    relations_returned INTEGER NOT NULL DEFAULT 0,
    api_key           TEXT REFERENCES mnemosine_mgmt.api_keys(key) ON DELETE SET NULL,
    feedback_rating   TEXT CHECK (feedback_rating IN ('good', 'bad')),
    feedback_comment  TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS query_log_graph_id_idx ON mnemosine_mgmt.query_log (graph_id);
CREATE INDEX IF NOT EXISTS query_log_created_at_idx ON mnemosine_mgmt.query_log (created_at);
```

### 5.2 Answer Feedback

Aggiornamento del record di query log esistente con il feedback:

```
POST /graphs/{graph_id}/queries/{query_id}/feedback
```

Richiede permesso `read`.

**Request body:**
```json
{
  "rating": "good" | "bad",
  "comment": "..."
}
```

- `rating`: obbligatorio
- `comment`: opzionale, max 1.000 caratteri

Se il `query_id` non appartiene al `graph_id` → `404`. Se il feedback è già presente → sovrascrive (l'utente può cambiare idea).

### 5.3 Stats API e Dashboard

`GET /graphs/{graph_id}/stats` — richiede permesso `read`

Query param opzionale: `?days=N` (default `30`, max `365`).

**Response:**
```json
{
  "period_days": 30,
  "queries_total": 1420,
  "avg_latency_ms": 340,
  "p95_latency_ms": 820,
  "total_embedding_tokens": 85000,
  "total_generation_tokens": 200000,
  "feedback_good_pct": 0.87,
  "feedback_count": 342,
  "entities_count": 3420,
  "relations_count": 8910,
  "review_pending_count": 12
}
```

L'admin UI include una dashboard con grafici per: query/giorno, latenza p50/p95, token usage, distribuzione strategy, feedback ratio, item in review pending.

---

## 6. Scope escluso

- Ontology template marketplace — postponed
- LlamaIndex reader — postponed
- Graph versioning / snapshot — postponed
- Source connectors (Notion, Confluence, Google Drive) — postponed
- Managed LLM (fase 2) — fuori scope di questo documento
