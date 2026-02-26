# Auth RBAC Redesign — Design Document

**Data:** 2026-02-26
**Stato:** Approvato

---

## 1. Obiettivo

Sostituire il modello di autorizzazione attuale (API key 1:1 con graph_id) con un sistema RBAC ispirato a Kubernetes:

- **Master key** (env var) per operazioni amministrative
- **API key** slegate dai graph, con accesso a più graph tramite role-binding
- **Role** = set di permessi nominato
- **RoleBinding** = lega una API key a un Role per un Graph specifico
- **Typed payloads**: `LLMConfig` esplicito nella creazione del graph

---

## 2. Modello RBAC

### Permessi

| Permission | Operazioni |
|---|---|
| `read` | `GET /graphs/{id}`, `POST /graphs/{id}/query`, `GET /graphs/{id}/ontology` |
| `write` | `PUT /graphs/{id}/ontology`, `POST /graphs/{id}/ingest`, `GET /jobs/{id}` |
| `admin` | tutti i precedenti (riservato a usi futuri su operazioni di graph management) |

### Role

Un set di permessi nominato, riutilizzabile:

```
Role "reader"  → permissions: ["read"]
Role "writer"  → permissions: ["read", "write"]
Role "owner"   → permissions: ["read", "write", "admin"]
```

### RoleBinding

Lega una API key a un Role *per un Graph specifico*:

```
RoleBinding: api_key="abc" + role="writer" + graph="uuid-1"
RoleBinding: api_key="abc" + role="reader" + graph="uuid-2"
```

La stessa API key ottiene permessi diversi su graph diversi. I permessi su un graph si ottengono aggregando tutti i ruoli bindati per quella chiave su quel graph.

---

## 3. Schema DB (migration 002)

```sql
-- Rimuovere graph_id da api_keys, aggiungere name
ALTER TABLE mnemosine_mgmt.api_keys DROP COLUMN graph_id;
ALTER TABLE mnemosine_mgmt.api_keys ADD COLUMN name TEXT NOT NULL DEFAULT '';

-- Roles
CREATE TABLE mnemosine_mgmt.roles (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT NOT NULL UNIQUE,
    permissions TEXT[] NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- RoleBindings
CREATE TABLE mnemosine_mgmt.role_bindings (
    id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    api_key   TEXT NOT NULL REFERENCES mnemosine_mgmt.api_keys(key) ON DELETE CASCADE,
    role_id   UUID NOT NULL REFERENCES mnemosine_mgmt.roles(id) ON DELETE CASCADE,
    graph_id  UUID NOT NULL REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (api_key, role_id, graph_id)
);

CREATE INDEX role_bindings_api_key_idx ON mnemosine_mgmt.role_bindings (api_key);
CREATE INDEX role_bindings_graph_id_idx ON mnemosine_mgmt.role_bindings (graph_id);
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

GET    /roles                          → lista tutti i ruoli
POST   /roles                          → crea role (body: {name, permissions[]})
DELETE /roles/{role_id}                → elimina role

GET    /role-bindings                  → lista binding (query params: ?api_key=&graph_id=)
POST   /role-bindings                  → crea binding (body: {api_key, role_id, graph_id})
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
async def validate_master_key(x_master_key: str = Header()) -> None:
    if x_master_key != settings.master_key:
        raise HTTPException(status_code=401, detail="Invalid master key")

async def require_permission(
    graph_id: str,
    permission: str,
    x_api_key: str = Header(),
) -> None:
    """Verifica che la chiave abbia il permesso richiesto sul graph."""
    rows = await fetch_all(
        """
        SELECT r.permissions
        FROM mnemosine_mgmt.role_bindings rb
        JOIN mnemosine_mgmt.roles r ON r.id = rb.role_id
        WHERE rb.api_key = $1 AND rb.graph_id = $2
        """,
        x_api_key, graph_id,
    )
    if not rows:
        raise HTTPException(status_code=403, detail="Access denied")
    all_perms = {p for row in rows for p in row["permissions"]}
    if permission not in all_perms:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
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
│       ├── roles.py                   # nuovo router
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
