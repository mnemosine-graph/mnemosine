# Mnemosine — Admin UI Dashboard

**Data:** 2026-03-17
**Stato:** Approvato

---

## 1. Obiettivo

Aggiungere una Dashboard all'Admin UI con statistiche per ogni knowledge graph:
- Conteggio entità totali e breakdown per classe ontologica
- Conteggio relazioni totali
- Job history recente (ultimi 10 job, qualsiasi status)

La Dashboard è accessibile a tutti gli utenti con accesso al graph (permission `"read"`). Quando nessun graph è selezionato, viene mostrata una pagina di overview globale con la lista di tutti i graph accessibili e le relative stats aggregate.

---

## 2. Backend

### 2.1 Nuovi file

**`mnemosine/models/stats.py`**

```python
from __future__ import annotations
from pydantic import BaseModel

class EntityClassCount(BaseModel):
    class_name: str
    count: int

class RecentJob(BaseModel):
    id: str
    file_name: str | None
    status: str
    created_at: str
    completed_at: str | None
    entities_created: int | None
    relations_created: int | None

class GraphStats(BaseModel):
    entity_count: int
    entity_classes: list[EntityClassCount]  # ordinati per count DESC
    relation_count: int
    job_count: int          # job con status='completed'
    recent_jobs: list[RecentJob]  # ultimi 10, qualsiasi status, ORDER BY created_at DESC
```

**`mnemosine/db/stats.py`**

Import necessari: `from mnemosine.db.age import age_execute, parse_agtype_value` e `from mnemosine.db.postgres import fetch_all, fetch_one`.

Tre funzioni async:

```python
async def get_entity_class_counts(graph_id: str) -> list[EntityClassCount]:
    """Conta le entità per classe da node_embeddings."""
    rows = await fetch_all(
        """SELECT entity_class, COUNT(*)::int AS cnt
           FROM mnemosine_mgmt.node_embeddings
           WHERE graph_id = $1
           GROUP BY entity_class
           ORDER BY cnt DESC""",
        graph_id,
    )
    return [EntityClassCount(class_name=r["entity_class"], count=r["cnt"]) for r in rows]


async def get_relation_count(graph_id: str) -> int:
    """Conta le relazioni nel grafo AGE.

    Returns 0 if the graph is empty or has no edges.
    """
    graph_name = f"graph_{graph_id.replace('-', '_')}"
    sql = f"""
        SELECT * FROM cypher('{graph_name}', $$
            MATCH ()-[r]->()
            RETURN COUNT(r) AS n
        $$) AS (n agtype)
    """
    rows = await age_execute(sql)
    if not rows:
        return 0
    # AGE returns agtype scalars; parse_agtype_value strips the type suffix
    # and json.loads the inner value → returns a Python int or float.
    return int(parse_agtype_value(rows[0]["n"]))


async def get_job_stats(graph_id: str) -> tuple[int, list[RecentJob]]:
    """Restituisce (job_count_completed, ultimi_10_job)."""
    rows = await fetch_all(
        """SELECT id, file_name, status, created_at, completed_at, result
           FROM mnemosine_mgmt.ingestion_jobs
           WHERE graph_id = $1
           ORDER BY created_at DESC
           LIMIT 10""",
        graph_id,
    )
    completed_row = await fetch_one(
        """SELECT COUNT(*)::int AS n
           FROM mnemosine_mgmt.ingestion_jobs
           WHERE graph_id = $1 AND status = 'completed'""",
        graph_id,
    )
    recent_jobs = [
        RecentJob(
            id=str(r["id"]),
            file_name=r["file_name"],
            status=r["status"],
            created_at=r["created_at"].isoformat(),
            completed_at=r["completed_at"].isoformat() if r["completed_at"] else None,
            entities_created=r["result"].get("entities_created") if r["result"] else None,
            relations_created=r["result"].get("relations_created") if r["result"] else None,
        )
        for r in rows
    ]
    return (completed_row["n"] if completed_row else 0), recent_jobs
```

**`mnemosine/api/routers/stats.py`**

```python
from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends

from mnemosine.api.deps import require_permission
from mnemosine.db.stats import get_entity_class_counts, get_relation_count, get_job_stats
from mnemosine.models.stats import GraphStats

logger = structlog.get_logger()

router = APIRouter(tags=["stats"])


@router.get(
    "/graphs/{graph_id}/stats",
    response_model=GraphStats,
    dependencies=[Depends(require_permission("read"))],
)
async def graph_stats(graph_id: str) -> GraphStats:
    """Restituisce le statistiche aggregate del graph.

    Args:
        graph_id: UUID del graph da interrogare.

    Returns:
        GraphStats con entity count, relation count, job count e job recenti.
    """
    classes = await get_entity_class_counts(graph_id)
    entity_count = sum(c.count for c in classes)
    relation_count = await get_relation_count(graph_id)
    job_count, recent_jobs = await get_job_stats(graph_id)
    logger.info("stats.fetched", graph_id=graph_id, entity_count=entity_count)
    return GraphStats(
        entity_count=entity_count,
        entity_classes=classes,
        relation_count=relation_count,
        job_count=job_count,
        recent_jobs=recent_jobs,
    )
```

### 2.2 Registrazione router

In `mnemosine/api/main.py`, aggiungere:
```python
from mnemosine.api.routers import ..., stats
...
app.include_router(stats.router)
```

### 2.3 Auth

`require_permission("read")` come dependency FastAPI. Accettano sia `X-Master-Key` (master, bypass role check) che `X-Api-Key` (reader+, verifica role_bindings). Questo è lo stesso meccanismo di tutti gli altri endpoint graph-scoped.

**Nota deliberata:** L'endpoint stats espone il job history a chi ha permission `"read"`, mentre l'endpoint `GET /graphs/{id}/jobs` (in `ingest.py`) richiede `"write"`. Questa è una scelta intenzionale: le statistiche aggregate (entity count, job count, job recenti) sono informazioni di osservabilità utili a tutti gli utenti con accesso al graph, non solo a chi può ingerire. Il job history nella dashboard mostra solo le ultime 10 voci e non espone dati operativi sensibili.

### 2.4 Errori

- Graph non trovato o non accessibile → `require_permission` solleva `HTTPException(403)` (comportamento già esistente)
- Graph AGE vuoto (nessuna relazione) → `get_relation_count` restituisce `0`
- `node_embeddings` vuoto → `entity_count=0`, `entity_classes=[]`

---

## 3. Frontend

### 3.1 API types (`admin-ui/src/api/types.ts`)

Aggiungere:
```typescript
export interface EntityClassCount {
  class_name: string;
  count: number;
}

export interface RecentJob {
  id: string;
  file_name: string | null;
  status: "pending" | "running" | "completed" | "failed";
  created_at: string;
  completed_at: string | null;
  entities_created: number | null;
  relations_created: number | null;
}

export interface GraphStats {
  entity_count: number;
  entity_classes: EntityClassCount[];
  relation_count: number;
  job_count: number;
  recent_jobs: RecentJob[];
}
```

### 3.2 API client (`admin-ui/src/api/client.ts`)

Aggiungere un metodo (usa `this.request<T>()`, che è il metodo privato dell'`ApiClient`):
```typescript
getGraphStats(graphId: string): Promise<GraphStats> {
  return this.request<GraphStats>(`/graphs/${graphId}/stats`);
}
```

### 3.3 `DashboardPage.tsx` (nuovo)

Componente React per la route `/overview` quando un graph è selezionato.

**Struttura:**
1. **Stat cards** (riga orizzontale): Entità totali | Relazioni totali | Job completati
2. **Sezione inferiore** (due colonne):
   - **Entità per classe**: lista con barra CSS proporzionale + conteggio, ordinata per count DESC. Larghezza barra = `(count / entity_count) * 100%`. Nessuna libreria di charting.
   - **Job recenti**: tabella con colonne File, Status (badge colorato ✓/✗), Entità, Rel., Data (created_at, formato locale breve)

**Comportamento:**
- Al mount: chiama `client.getGraphStats(graphId)`, mostra Ant Design `<Spin>` durante il caricamento
- Errore fetch: mostra `<Alert type="error">` con messaggio
- Graph vuoto (0 entità): mostra stat card a zero, sezione "Entità per classe" mostra messaggio "Nessuna entità ancora ingerita"

**Props:** `{ graphId: string }`

### 3.4 `GlobalOverviewPage.tsx` (nuovo)

Componente React per la route `/overview` quando nessun graph è selezionato.

**Struttura:**
- Titolo "I tuoi graph" + sottotitolo
- Griglia di card, una per graph: nome graph, entity_count, relation_count, status e data ultimo job
- Card "+ Crea nuovo graph" (dashed border), visibile solo se `isMaster`; click → naviga a `/create-graph`

**Props:** `{ onGraphSelect: (graphId: string) => void; isMaster: boolean }`

**Comportamento:**
- Al mount: chiama `client.listGraphs()` per ottenere la lista dei graph accessibili. `listGraphs()` chiama `GET /graphs`, che con `X-Api-Key` restituisce solo i graph a cui la chiave ha accesso (via role_bindings); con `X-Master-Key` restituisce tutti i graph. Funziona correttamente per entrambi i tipi di autenticazione.
- Poi chiama `client.getGraphStats(graphId)` per ogni graph in parallelo (`Promise.all`). Se una singola chiamata fallisce (es. graph non ancora indicizzato), la card mostra `—` invece dei numeri.
- Click su card graph → chiama `onGraphSelect(graphId)`, poi naviga a `/overview`

### 3.5 `AppLayout.tsx` (modifica)

Aggiungere **Overview** come primo tab nel `graphNavOptions`. Aggiornare il blocco `currentPage` per includere Overview e mantenere tutti i casi esistenti:

```typescript
// Determine current page from pathname
let currentPage = "overview";
if (pathname.startsWith("/retrieval")) currentPage = "retrieval";
else if (pathname.startsWith("/ingestion")) currentPage = "ingestion";
else if (pathname.startsWith("/ontology")) currentPage = "ontology";
else if (pathname.startsWith("/api-keys")) currentPage = "api-keys";
else if (pathname.startsWith("/role-bindings")) currentPage = "role-bindings";
else if (pathname.startsWith("/create-graph")) currentPage = "create-graph";

// Graph-scoped nav options
const graphNavOptions = [
  { label: <span data-testid="nav-tab-overview">Overview</span>, value: "overview" },
  { label: <span data-testid="nav-tab-retrieval">Retrieval</span>, value: "retrieval" },
];
if (canWrite) {
  graphNavOptions.push({ label: <span data-testid="nav-tab-ingestion">Ingestion</span>, value: "ingestion" });
}
if (isMaster && selectedGraph) {
  graphNavOptions.push({ label: <span data-testid="nav-tab-ontology">Ontology</span>, value: "ontology" });
}
```

Il resto di `AppLayout` resta invariato.

### 3.6 `App.tsx` (modifica)

Aggiungere import e route `/overview`. Cambiare il catch-all da `/retrieval` a `/overview`.

**Nota:** Il cambio del catch-all modifica il comportamento predefinito al login — gli utenti atterreranno su `/overview` invece di `/retrieval`. Questo è intenzionale: la Dashboard è il punto di ingresso naturale per orientarsi nel graph.

```typescript
import DashboardPage from "./pages/DashboardPage";
import GlobalOverviewPage from "./pages/GlobalOverviewPage";

// Aggiungere handleGraphSelect (wrapper su setSelectedGraph + navigate):
const handleGraphSelect = (graphId: string) => {
  setSelectedGraph(graphId);
  navigate("/overview");
};

// In Routes, aggiungere PRIMA della route /retrieval:
<Route
  path="/overview"
  element={
    selectedGraph
      ? <DashboardPage graphId={selectedGraph} />
      : <GlobalOverviewPage onGraphSelect={handleGraphSelect} isMaster={isMaster} />
  }
/>

// Cambiare il catch-all:
<Route path="*" element={<Navigate to="/overview" replace />} />
```

`navigate` viene ottenuto da `useNavigate()` già importato (o da aggiungere se non presente).

---

## 4. Routing

| Stato | Route | Componente |
|-------|-------|------------|
| Nessun graph | `/overview` | `GlobalOverviewPage` |
| Graph selezionato | `/overview` | `DashboardPage` |
| Graph selezionato | `/retrieval` | `GraphExplorer` (invariato) |
| Graph selezionato | `/ingestion` | `IngestionPage` (invariato) |
| Catch-all | `*` | `Navigate to="/overview"` (era `/retrieval`) |

La route `/overview` usa la stessa strategia degli altri route graph-scoped: stessa path per tutti, comportamento condizionale su `selectedGraph`. Questo è consistente col pattern esistente nel codebase.

---

## 5. File coinvolti

| File | Modifica |
|------|----------|
| `mnemosine/models/stats.py` | nuovo — Pydantic models |
| `mnemosine/db/stats.py` | nuovo — helper DB aggregation |
| `mnemosine/api/routers/stats.py` | nuovo — endpoint GET /graphs/{id}/stats |
| `mnemosine/api/main.py` | aggiunge `stats.router` |
| `admin-ui/src/api/types.ts` | aggiunge `GraphStats`, `EntityClassCount`, `RecentJob` |
| `admin-ui/src/api/client.ts` | aggiunge `getGraphStats()` |
| `admin-ui/src/pages/DashboardPage.tsx` | nuovo |
| `admin-ui/src/pages/GlobalOverviewPage.tsx` | nuovo |
| `admin-ui/src/components/layout/AppLayout.tsx` | aggiunge tab Overview, aggiorna currentPage |
| `admin-ui/src/App.tsx` | aggiunge route `/overview`, catch-all, handleGraphSelect |

**File non toccati:** pipeline di ingestion, formatters, strategie di retrieval, auth, config, DB migrations.

---

## 6. Testing

**Unit test backend (`tests/unit/test_stats.py`):**
- `get_entity_class_counts`: mock `fetch_all`, verifica ordinamento DESC e mapping corretto
- `get_relation_count`: mock `age_execute`, verifica `parse_agtype_value` + conversione a int; verifica ritorno 0 per lista vuota
- `get_job_stats`: mock `fetch_all` + `fetch_one`, verifica count completati e mapping `RecentJob` (con result JSONB null e non-null; con completed_at null)
- Endpoint `GET /graphs/{id}/stats`: mock delle 3 funzioni DB, verifica response model e status 200; verifica 403 per key non autorizzata

**Frontend:** test manuale con graph reale dopo il deploy.
