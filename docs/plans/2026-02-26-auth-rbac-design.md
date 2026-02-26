# Auth RBAC Redesign — Design Document

**Data:** 2026-02-26
**Stato:** Approvato

---

## 1. Obiettivo

Sostituire il modello di autorizzazione attuale (API key 1:1 con graph_id) con un sistema RBAC ispirato a Kubernetes:

- **Master key** (env var) per operazioni amministrative
- **API key** slegate dai graph, con accesso a più graph tramite role-binding
- **Role** = enum fisso nel codice (`reader`, `writer`, `admin`) — nessuna tabella DB
- **RoleBinding** = lega una API key a un ruolo *per un Graph specifico*
- **Typed payloads**: `LLMConfig` esplicito nella creazione del graph

---

## 2. Modello RBAC

### Permessi

| Permission | Operazioni |
|---|---|
| `read` | `GET /graphs/{id}`, `POST /graphs/{id}/query`, `GET /graphs/{id}/ontology` |
| `write` | `PUT /graphs/{id}/ontology`, `POST /graphs/{id}/ingest`, `GET /jobs/{id}` |
| `admin` | tutti i precedenti (riservato a usi futuri su operazioni di graph management) |

### Role (fissi nel codice)

I ruoli sono un enum — nessuna tabella DB:

```python
ROLE_PERMISSIONS = {
    "reader": {"read"},
    "writer": {"read", "write"},
    "admin":  {"read", "write", "admin"},
}
```

### RoleBinding

Lega una API key a un ruolo *per un Graph specifico*:

```
RoleBinding: api_key="abc" + role="writer" + graph="uuid-1"
RoleBinding: api_key="abc" + role="reader" + graph="uuid-2"
```

La stessa API key ottiene permessi diversi su graph diversi. I permessi su un graph si ottengono mappando il ruolo via `ROLE_PERMISSIONS`.

---

## 3. Schema DB (migration 002)

```sql
-- Rimuovere graph_id da api_keys, aggiungere name
ALTER TABLE mnemosine_mgmt.api_keys DROP COLUMN IF EXISTS graph_id;
ALTER TABLE mnemosine_mgmt.api_keys ADD COLUMN IF NOT EXISTS name TEXT NOT NULL DEFAULT '';

-- RoleBindings (role è un enum fisso: reader | writer | admin)
CREATE TABLE IF NOT EXISTS mnemosine_mgmt.role_bindings (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    api_key    TEXT NOT NULL REFERENCES mnemosine_mgmt.api_keys(key) ON DELETE CASCADE,
    graph_id   UUID NOT NULL REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    role       TEXT NOT NULL CHECK (role IN ('reader', 'writer', 'admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (api_key, graph_id, role)
);

CREATE INDEX IF NOT EXISTS role_bindings_api_key_idx ON mnemosine_mgmt.role_bindings (api_key);
CREATE INDEX IF NOT EXISTS role_bindings_graph_id_idx ON mnemosine_mgmt.role_bindings (graph_id);
```

---

## 4. Configurazione

`Settings` (pydantic-settings) aggiunge:

```python
master_key: str  # env: MASTER_KEY
```

`MASTER_KEY` è obbligatoria: il servizio non si avvia senza di essa.

---

## 5. API

### Protetti da Master Key (`X-Master-Key`)

```
GET    /graphs                         → lista tutti i graph
POST   /graphs                         → crea graph (body: CreateGraphRequest)
DELETE /graphs/{graph_id}              → elimina graph

GET    /api-keys                       → lista tutte le API key
POST   /api-keys                       → crea API key (body: {name})
DELETE /api-keys/{key}                 → revoca API key

GET    /role-bindings                  → lista binding (query params: ?api_key=&graph_id=)
POST   /role-bindings                  → crea binding (body: {api_key, graph_id, role})
DELETE /role-bindings/{binding_id}     → rimuovi binding
```

### Protetti da API Key (`X-Api-Key`) con check permesso

```
GET  /graphs                           → lista graph accessibili alla chiave (read)
GET  /graphs/{graph_id}                → richiede: read
PUT  /graphs/{graph_id}/ontology       → richiede: write
GET  /graphs/{graph_id}/ontology       → richiede: read
POST /graphs/{graph_id}/ingest         → richiede: write
GET  /jobs/{job_id}                    → richiede: write sul graph del job
POST /graphs/{graph_id}/query          → richiede: read
GET  /graphs/{graph_id}/query/formats  → richiede: read
```

### GET /graphs — comportamento duale

Lo stesso endpoint rileva quale header è presente:
- `X-Master-Key` valida → restituisce tutti i graph
- `X-Api-Key` valida → restituisce solo i graph con almeno un RoleBinding attivo per quella chiave
- Nessun header valido → `401`

---

## 6. Auth middleware (`deps.py`)

```python
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "reader": {"read"},
    "writer": {"read", "write"},
    "admin":  {"read", "write", "admin"},
}

async def validate_master_key(x_master_key: str = Header()) -> None:
    if x_master_key != settings.master_key:
        raise HTTPException(status_code=401, detail="Invalid master key")

async def check_permission(api_key: str, graph_id: str, permission: str) -> None:
    """Verifica che la chiave abbia il permesso richiesto sul graph."""
    rows = await fetch_all(
        "SELECT role FROM mnemosine_mgmt.role_bindings WHERE api_key = $1 AND graph_id = $2",
        api_key, graph_id,
    )
    if not rows:
        raise HTTPException(status_code=403, detail="Access denied")
    all_perms = {p for row in rows for p in ROLE_PERMISSIONS.get(row["role"], set())}
    if permission not in all_perms:
        raise HTTPException(status_code=403, detail="Insufficient permissions")

def require_permission(permission: str):
    """Factory: ritorna una dependency FastAPI che legge graph_id dal path."""
    async def _dep(request: Request, x_api_key: str = Header()) -> None:
        graph_id = request.path_params.get("graph_id", "")
        await check_permission(x_api_key, graph_id, permission)
    return _dep
```

Ogni router usa `Depends` con il permesso appropriato:
```python
@router.post("/{graph_id}/ingest")
async def ingest(graph_id: str, _: None = Depends(require_write(graph_id))):
    ...
```

---

## 7. Typed payloads

`CreateGraphRequest` usa `LLMConfig` esplicito (modello già in `models/graph.py`):

```python
class CreateGraphRequest(BaseModel):
    name: str
    llm_config: LLMConfig

    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "medical-kg",
                "llm_config": {
                    "extraction": {
                        "provider": "openai",
                        "base_url": "https://api.openai.com/v1",
                        "model": "gpt-4o-mini",
                        "api_key": "sk-..."
                    },
                    "embedding": {
                        "provider": "openai",
                        "base_url": "https://api.openai.com/v1",
                        "model": "text-embedding-3-small",
                        "api_key": "sk-..."
                    }
                }
            }
        }
    }
```

---

## 8. Struttura file modificati/aggiunti

```
mnemosine/
├── config.py                          # aggiunge master_key: str
├── api/
│   ├── deps.py                        # validate_master_key, require_permission
│   └── routers/
│       ├── graphs.py                  # endpoint aggiornati + GET /graphs duale
│       ├── api_keys.py                # nuovo router (era in graphs.py)
│       └── role_bindings.py           # nuovo router
├── models/
│   └── graph.py                       # CreateGraphRequest con LLMConfig tipizzato
└── db/
    └── migrations/
        └── 002_rbac_schema.sql        # ALTER + nuove tabelle
```

---

## 9. Testing

- **Unit**: mock DB, verifica `require_permission` con permessi presenti/assenti, verifica `validate_master_key`
- **Comportamento duale `GET /graphs`**: test con master key, con api key, con nessun header
- **Migration**: idempotente (`IF NOT EXISTS`, `IF EXISTS`)
