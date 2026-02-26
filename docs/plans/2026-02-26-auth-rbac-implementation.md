# Auth RBAC Redesign — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Sostituire il modello di auth 1:1 (api_key→graph) con RBAC K8s-inspired: master key per operazioni admin, Role + RoleBinding per accesso multi-graph.

**Architecture:** `MASTER_KEY` env var protegge tutti gli endpoint amministrativi. Le API key vengono slegate da graph_id e ottengono accesso tramite RoleBindings (api_key + role + graph_id). Un dependency factory `require_permission(perm)` usa `request.path_params["graph_id"]` per fare il check inline senza boilerplate nei router.

**Tech Stack:** FastAPI (Depends, Request, Header), asyncpg, pydantic-settings, PostgreSQL migration SQL, pytest + httpx TestClient.

---

### Task 1: DB migration 002

**Files:**
- Create: `mnemosine/db/migrations/002_rbac_schema.sql`

**Step 1: Write il file di migrazione**

```sql
-- 002_rbac_schema.sql
-- RBAC: decouple api_keys from graph_id, add roles + role_bindings.

ALTER TABLE mnemosine_mgmt.api_keys DROP COLUMN IF EXISTS graph_id;
ALTER TABLE mnemosine_mgmt.api_keys ADD COLUMN IF NOT EXISTS name TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.roles (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT NOT NULL UNIQUE,
    permissions TEXT[] NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.role_bindings (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    api_key    TEXT NOT NULL REFERENCES mnemosine_mgmt.api_keys(key) ON DELETE CASCADE,
    role_id    UUID NOT NULL REFERENCES mnemosine_mgmt.roles(id) ON DELETE CASCADE,
    graph_id   UUID NOT NULL REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (api_key, role_id, graph_id)
);

CREATE INDEX IF NOT EXISTS role_bindings_api_key_idx
    ON mnemosine_mgmt.role_bindings (api_key);
CREATE INDEX IF NOT EXISTS role_bindings_graph_id_idx
    ON mnemosine_mgmt.role_bindings (graph_id);
```

**Step 2: Verifica che il file esista**

```bash
ls mnemosine/db/migrations/
```
Expected: `001_mgmt_schema.sql  002_rbac_schema.sql`

**Step 3: Commit**

```bash
git add mnemosine/db/migrations/002_rbac_schema.sql
git commit -m "feat: RBAC migration — decouple api_keys, add roles + role_bindings"
```

---

### Task 2: Config — aggiungi master_key

**Files:**
- Modify: `mnemosine/config.py`
- Test: `tests/unit/test_config.py`

**Step 1: Scrivi il test (fallirà)**

```python
# tests/unit/test_config.py
from __future__ import annotations

import os
import pytest


def test_settings_requires_master_key() -> None:
    """Settings deve fallire se MASTER_KEY non è impostata."""
    import importlib
    import mnemosine.config as cfg_module

    original = os.environ.pop("MASTER_KEY", None)
    try:
        with pytest.raises(Exception):
            importlib.reload(cfg_module)
            _ = cfg_module.Settings()
    finally:
        if original is not None:
            os.environ["MASTER_KEY"] = original


def test_settings_reads_master_key_from_env() -> None:
    os.environ["MASTER_KEY"] = "test-secret"
    from mnemosine.config import Settings
    s = Settings()
    assert s.master_key == "test-secret"
```

**Step 2: Esegui — atteso FAIL**

```bash
uv run pytest tests/unit/test_config.py -v
```
Expected: FAIL — `Settings` non ha `master_key`

**Step 3: Implementa**

Sostituisci `mnemosine/config.py`:

```python
from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://mnemosine:mnemosine@localhost:5432/mnemosine"
    redis_url: str = "redis://localhost:6379/0"
    log_format: str = "console"
    master_key: str  # obbligatoria — il servizio non parte senza MASTER_KEY

    model_config = {"env_file": ".env"}


settings = Settings()
```

**Step 4: Esegui — atteso PASS**

```bash
MASTER_KEY=test-secret uv run pytest tests/unit/test_config.py -v
```

**Step 5: Aggiorna .env.example**

Aggiungi a `.env.example`:
```
MASTER_KEY=change-me-in-production
```

**Step 6: Commit**

```bash
git add mnemosine/config.py tests/unit/test_config.py .env.example
git commit -m "feat: add required MASTER_KEY to Settings"
```

---

### Task 3: Modelli Pydantic — Role, RoleBinding, ApiKey aggiornato

**Files:**
- Modify: `mnemosine/models/graph.py`
- Test: `tests/unit/test_models.py` (aggiungi casi)

**Step 1: Aggiungi i test**

In fondo a `tests/unit/test_models.py` aggiungi:

```python
def test_role_model_validates_permissions() -> None:
    from mnemosine.models.graph import Role
    import uuid
    from datetime import datetime, timezone

    role = Role(
        id=uuid.uuid4(),
        name="writer",
        permissions=["read", "write"],
        created_at=datetime.now(timezone.utc),
    )
    assert "write" in role.permissions


def test_api_key_model_no_graph_id() -> None:
    from mnemosine.models.graph import ApiKey
    from datetime import datetime, timezone

    key = ApiKey(key="abc", name="test-key", created_at=datetime.now(timezone.utc))
    assert key.name == "test-key"
    assert not hasattr(key, "graph_id")
```

**Step 2: Esegui — atteso FAIL**

```bash
uv run pytest tests/unit/test_models.py::test_role_model_validates_permissions tests/unit/test_models.py::test_api_key_model_no_graph_id -v
```

**Step 3: Aggiorna `mnemosine/models/graph.py`**

```python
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
    name: str
    created_at: datetime


class Role(BaseModel):
    id: uuid.UUID
    name: str
    permissions: list[str]
    created_at: datetime


class RoleBinding(BaseModel):
    id: uuid.UUID
    api_key: str
    role_id: uuid.UUID
    graph_id: uuid.UUID
    created_at: datetime
```

**Step 4: Esegui tutti i model test — atteso PASS**

```bash
uv run pytest tests/unit/test_models.py -v
```

**Step 5: Commit**

```bash
git add mnemosine/models/graph.py tests/unit/test_models.py
git commit -m "feat: add Role, RoleBinding models; decouple ApiKey from graph_id"
```

---

### Task 4: deps.py — validate_master_key + require_permission

**Files:**
- Modify: `mnemosine/api/deps.py`
- Modify: `tests/unit/test_auth.py`

**Step 1: Riscrivi i test in `tests/unit/test_auth.py`**

```python
from __future__ import annotations

import os
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from starlette.testclient import TestClient


# ── validate_master_key ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_valid_master_key_passes() -> None:
    os.environ["MASTER_KEY"] = "secret"
    from mnemosine.config import Settings
    with patch("mnemosine.api.deps.settings", Settings()):
        from mnemosine.api.deps import validate_master_key
        await validate_master_key("secret")  # must not raise


@pytest.mark.asyncio
async def test_invalid_master_key_raises_401() -> None:
    os.environ["MASTER_KEY"] = "secret"
    from mnemosine.config import Settings
    with patch("mnemosine.api.deps.settings", Settings()):
        from mnemosine.api.deps import validate_master_key
        with pytest.raises(HTTPException) as exc_info:
            await validate_master_key("wrong")
    assert exc_info.value.status_code == 401


# ── check_permission ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_permission_granted_when_role_has_perm() -> None:
    from mnemosine.api.deps import check_permission

    mock_rows = [{"permissions": ["read", "write"]}]
    with patch("mnemosine.api.deps.fetch_all", new_callable=AsyncMock,
               return_value=mock_rows):
        await check_permission("api-key", "graph-uuid", "write")  # must not raise


@pytest.mark.asyncio
async def test_permission_denied_when_no_bindings() -> None:
    from mnemosine.api.deps import check_permission

    with patch("mnemosine.api.deps.fetch_all", new_callable=AsyncMock,
               return_value=[]):
        with pytest.raises(HTTPException) as exc_info:
            await check_permission("api-key", "graph-uuid", "read")
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_permission_denied_when_perm_missing() -> None:
    from mnemosine.api.deps import check_permission

    mock_rows = [{"permissions": ["read"]}]
    with patch("mnemosine.api.deps.fetch_all", new_callable=AsyncMock,
               return_value=mock_rows):
        with pytest.raises(HTTPException) as exc_info:
            await check_permission("api-key", "graph-uuid", "write")
    assert exc_info.value.status_code == 403
```

**Step 2: Esegui — atteso FAIL**

```bash
uv run pytest tests/unit/test_auth.py -v
```

**Step 3: Riscrivi `mnemosine/api/deps.py`**

```python
from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Header, HTTPException, Request

from mnemosine.config import settings
from mnemosine.db.postgres import fetch_all


async def validate_master_key(x_master_key: str = Header()) -> None:
    """Validate the X-Master-Key header.

    Args:
        x_master_key: Value of the X-Master-Key request header.

    Raises:
        HTTPException: 401 if the key does not match MASTER_KEY.
    """
    if x_master_key != settings.master_key:
        raise HTTPException(status_code=401, detail="Invalid master key")


async def check_permission(api_key: str, graph_id: str, permission: str) -> None:
    """Verify that an API key has the given permission on a graph.

    Args:
        api_key: The API key to check.
        graph_id: The graph UUID to check access for.
        permission: Required permission ('read', 'write', or 'admin').

    Raises:
        HTTPException: 403 if access is denied or permission is insufficient.
    """
    rows = await fetch_all(
        """
        SELECT r.permissions
        FROM mnemosine_mgmt.role_bindings rb
        JOIN mnemosine_mgmt.roles r ON r.id = rb.role_id
        WHERE rb.api_key = $1 AND rb.graph_id = $2
        """,
        api_key,
        graph_id,
    )
    if not rows:
        raise HTTPException(status_code=403, detail="Access denied")
    all_perms = {p for row in rows for p in row["permissions"]}
    if permission not in all_perms:
        raise HTTPException(status_code=403, detail="Insufficient permissions")


def require_permission(permission: str) -> Callable[..., Coroutine[Any, Any, None]]:
    """Return a FastAPI dependency that checks the API key against graph_id from the URL.

    Args:
        permission: Required permission ('read', 'write', or 'admin').

    Returns:
        An async FastAPI dependency function.
    """
    async def _dep(request: Request, x_api_key: str = Header()) -> None:
        graph_id = request.path_params.get("graph_id", "")
        await check_permission(x_api_key, graph_id, permission)

    return _dep
```

**Step 4: Esegui — atteso PASS**

```bash
MASTER_KEY=secret uv run pytest tests/unit/test_auth.py -v
```

**Step 5: Commit**

```bash
git add mnemosine/api/deps.py tests/unit/test_auth.py
git commit -m "feat: RBAC deps — validate_master_key, check_permission, require_permission"
```

---

### Task 5: Nuovo router api_keys.py

**Files:**
- Create: `mnemosine/api/routers/api_keys.py`
- Test in `tests/unit/test_api_routers.py` (aggiunta)

**Step 1: Aggiungi test**

In fondo a `tests/unit/test_api_routers.py` aggiungi:

```python
def test_list_api_keys_requires_master_key() -> None:
    import os
    os.environ["MASTER_KEY"] = "secret"
    from mnemosine.api.main import app
    client = TestClient(app)
    response = client.get("/api-keys")
    assert response.status_code == 422  # header mancante → FastAPI 422


def test_list_api_keys_with_wrong_master_key_returns_401() -> None:
    import os
    os.environ["MASTER_KEY"] = "secret"
    from mnemosine.api.main import app
    client = TestClient(app)
    response = client.get("/api-keys", headers={"X-Master-Key": "wrong"})
    assert response.status_code == 401


def test_create_api_key_with_master_key() -> None:
    import os
    os.environ["MASTER_KEY"] = "secret"
    with patch("mnemosine.api.routers.api_keys.execute",
               new_callable=AsyncMock) as mock_exec:
        mock_exec.return_value = "INSERT 1"
        from mnemosine.api.main import app
        client = TestClient(app)
        response = client.post(
            "/api-keys",
            json={"name": "test-key"},
            headers={"X-Master-Key": "secret"},
        )
    assert response.status_code == 201
    assert "key" in response.json()
```

**Step 2: Esegui — atteso FAIL (router non esiste)**

```bash
MASTER_KEY=secret uv run pytest tests/unit/test_api_routers.py::test_list_api_keys_requires_master_key -v
```

**Step 3: Crea `mnemosine/api/routers/api_keys.py`**

```python
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from mnemosine.api.deps import validate_master_key
from mnemosine.db.postgres import execute, fetch_all

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class CreateApiKeyRequest(BaseModel):
    name: str


@router.get("", dependencies=[Depends(validate_master_key)])
async def list_api_keys() -> list[dict[str, object]]:
    """List all API keys."""
    rows = await fetch_all(
        "SELECT key, name, created_at FROM mnemosine_mgmt.api_keys ORDER BY created_at DESC"
    )
    return [dict(r) for r in rows]


@router.post("", status_code=201, dependencies=[Depends(validate_master_key)])
async def create_api_key(body: CreateApiKeyRequest) -> dict[str, str]:
    """Create a new API key."""
    key = secrets.token_urlsafe(32)
    await execute(
        "INSERT INTO mnemosine_mgmt.api_keys (key, name) VALUES ($1, $2)",
        key,
        body.name,
    )
    return {"key": key, "name": body.name}


@router.delete("/{key}", status_code=204, dependencies=[Depends(validate_master_key)])
async def revoke_api_key(key: str) -> None:
    """Revoke an API key."""
    await execute("DELETE FROM mnemosine_mgmt.api_keys WHERE key=$1", key)
```

**Step 4: Registra il router in `mnemosine/api/main.py`**

Aggiungi l'import e `app.include_router(api_keys.router)`:

```python
from mnemosine.api.routers import api_keys, graphs, ingest, ontology, query

# nella sezione include_router:
app.include_router(api_keys.router)
```

**Step 5: Esegui — atteso PASS**

```bash
MASTER_KEY=secret uv run pytest tests/unit/test_api_routers.py -v
```

**Step 6: Commit**

```bash
git add mnemosine/api/routers/api_keys.py mnemosine/api/main.py tests/unit/test_api_routers.py
git commit -m "feat: /api-keys router (list, create, revoke)"
```

---

### Task 6: Nuovo router roles.py

**Files:**
- Create: `mnemosine/api/routers/roles.py`
- Test: `tests/unit/test_roles_router.py`

**Step 1: Scrivi i test**

```python
# tests/unit/test_roles_router.py
from __future__ import annotations

import os
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient


def _client() -> TestClient:
    os.environ["MASTER_KEY"] = "secret"
    from mnemosine.api.main import app
    return TestClient(app)


def test_list_roles_requires_master_key() -> None:
    response = _client().get("/roles")
    assert response.status_code == 422


def test_create_role_with_invalid_permission_returns_422() -> None:
    response = _client().post(
        "/roles",
        json={"name": "bad", "permissions": ["superuser"]},
        headers={"X-Master-Key": "secret"},
    )
    assert response.status_code == 422


def test_create_role_succeeds() -> None:
    with patch("mnemosine.api.routers.roles.execute",
               new_callable=AsyncMock, return_value="INSERT 1"):
        response = _client().post(
            "/roles",
            json={"name": "reader", "permissions": ["read"]},
            headers={"X-Master-Key": "secret"},
        )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "reader"
    assert "read" in data["permissions"]
```

**Step 2: Esegui — atteso FAIL**

```bash
MASTER_KEY=secret uv run pytest tests/unit/test_roles_router.py -v
```

**Step 3: Crea `mnemosine/api/routers/roles.py`**

```python
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import validate_master_key
from mnemosine.db.postgres import execute, fetch_all

router = APIRouter(prefix="/roles", tags=["roles"])

VALID_PERMISSIONS = {"read", "write", "admin"}


class CreateRoleRequest(BaseModel):
    name: str
    permissions: list[str]


@router.get("", dependencies=[Depends(validate_master_key)])
async def list_roles() -> list[dict[str, object]]:
    """List all roles."""
    rows = await fetch_all(
        "SELECT id, name, permissions, created_at FROM mnemosine_mgmt.roles ORDER BY name"
    )
    return [dict(r) for r in rows]


@router.post("", status_code=201, dependencies=[Depends(validate_master_key)])
async def create_role(body: CreateRoleRequest) -> dict[str, object]:
    """Create a named role with a set of permissions.

    Raises:
        HTTPException: 422 if any permission is not in {read, write, admin}.
    """
    invalid = set(body.permissions) - VALID_PERMISSIONS
    if invalid:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid permissions: {sorted(invalid)}. Valid: {sorted(VALID_PERMISSIONS)}",
        )
    role_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.roles (id, name, permissions) VALUES ($1, $2, $3)",
        role_id,
        body.name,
        body.permissions,
    )
    return {"id": role_id, "name": body.name, "permissions": body.permissions}


@router.delete("/{role_id}", status_code=204, dependencies=[Depends(validate_master_key)])
async def delete_role(role_id: str) -> None:
    """Delete a role by ID."""
    await execute("DELETE FROM mnemosine_mgmt.roles WHERE id=$1", role_id)
```

**Step 4: Registra il router in `mnemosine/api/main.py`**

```python
from mnemosine.api.routers import api_keys, graphs, ingest, ontology, query, roles

app.include_router(roles.router)
```

**Step 5: Esegui — atteso PASS**

```bash
MASTER_KEY=secret uv run pytest tests/unit/test_roles_router.py -v
```

**Step 6: Commit**

```bash
git add mnemosine/api/routers/roles.py mnemosine/api/main.py tests/unit/test_roles_router.py
git commit -m "feat: /roles router (list, create, delete)"
```

---

### Task 7: Nuovo router role_bindings.py

**Files:**
- Create: `mnemosine/api/routers/role_bindings.py`
- Test: `tests/unit/test_role_bindings_router.py`

**Step 1: Scrivi i test**

```python
# tests/unit/test_role_bindings_router.py
from __future__ import annotations

import os
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient


def _client() -> TestClient:
    os.environ["MASTER_KEY"] = "secret"
    from mnemosine.api.main import app
    return TestClient(app)


def test_list_bindings_requires_master_key() -> None:
    response = _client().get("/role-bindings")
    assert response.status_code == 422


def test_create_binding_succeeds() -> None:
    with patch("mnemosine.api.routers.role_bindings.execute",
               new_callable=AsyncMock, return_value="INSERT 1"):
        response = _client().post(
            "/role-bindings",
            json={
                "api_key": "key1",
                "role_id": "00000000-0000-0000-0000-000000000001",
                "graph_id": "00000000-0000-0000-0000-000000000002",
            },
            headers={"X-Master-Key": "secret"},
        )
    assert response.status_code == 201
    data = response.json()
    assert data["api_key"] == "key1"


def test_list_bindings_filtered_by_api_key() -> None:
    with patch("mnemosine.api.routers.role_bindings.fetch_all",
               new_callable=AsyncMock, return_value=[]) as mock_fetch:
        response = _client().get(
            "/role-bindings?api_key=key1",
            headers={"X-Master-Key": "secret"},
        )
    assert response.status_code == 200
    call_args = mock_fetch.call_args
    assert "key1" in call_args.args
```

**Step 2: Esegui — atteso FAIL**

```bash
MASTER_KEY=secret uv run pytest tests/unit/test_role_bindings_router.py -v
```

**Step 3: Crea `mnemosine/api/routers/role_bindings.py`**

```python
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import validate_master_key
from mnemosine.db.postgres import execute, fetch_all

router = APIRouter(prefix="/role-bindings", tags=["role-bindings"])


class CreateRoleBindingRequest(BaseModel):
    api_key: str
    role_id: str
    graph_id: str


@router.get("", dependencies=[Depends(validate_master_key)])
async def list_role_bindings(
    api_key: str | None = None,
    graph_id: str | None = None,
) -> list[dict[str, object]]:
    """List role bindings, optionally filtered by api_key or graph_id."""
    conditions: list[str] = []
    params: list[object] = []
    if api_key:
        params.append(api_key)
        conditions.append(f"api_key = ${len(params)}")
    if graph_id:
        params.append(graph_id)
        conditions.append(f"graph_id = ${len(params)}")
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    rows = await fetch_all(
        f"SELECT id, api_key, role_id, graph_id, created_at "  # noqa: S608
        f"FROM mnemosine_mgmt.role_bindings {where} ORDER BY created_at DESC",
        *params,
    )
    return [dict(r) for r in rows]


@router.post("", status_code=201, dependencies=[Depends(validate_master_key)])
async def create_role_binding(body: CreateRoleBindingRequest) -> dict[str, object]:
    """Bind an API key to a role for a specific graph."""
    binding_id = str(uuid.uuid4())
    try:
        await execute(
            "INSERT INTO mnemosine_mgmt.role_bindings (id, api_key, role_id, graph_id) "
            "VALUES ($1, $2, $3, $4)",
            binding_id,
            body.api_key,
            body.role_id,
            body.graph_id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=409,
            detail="Binding already exists or invalid reference",
        ) from exc
    return {
        "id": binding_id,
        "api_key": body.api_key,
        "role_id": body.role_id,
        "graph_id": body.graph_id,
    }


@router.delete("/{binding_id}", status_code=204, dependencies=[Depends(validate_master_key)])
async def delete_role_binding(binding_id: str) -> None:
    """Remove a role binding by ID."""
    await execute("DELETE FROM mnemosine_mgmt.role_bindings WHERE id=$1", binding_id)
```

**Step 4: Registra il router in `mnemosine/api/main.py`**

```python
from mnemosine.api.routers import api_keys, graphs, ingest, ontology, query, role_bindings, roles

app.include_router(role_bindings.router)
```

**Step 5: Esegui — atteso PASS**

```bash
MASTER_KEY=secret uv run pytest tests/unit/test_role_bindings_router.py -v
```

**Step 6: Commit**

```bash
git add mnemosine/api/routers/role_bindings.py mnemosine/api/main.py tests/unit/test_role_bindings_router.py
git commit -m "feat: /role-bindings router (list with filters, create, delete)"
```

---

### Task 8: Aggiorna graphs.py — master key + GET duale + LLMConfig tipizzato

**Files:**
- Modify: `mnemosine/api/routers/graphs.py`

**Step 1: Aggiungi test a `tests/unit/test_api_routers.py`**

```python
def test_create_graph_requires_master_key() -> None:
    import os
    os.environ["MASTER_KEY"] = "secret"
    from mnemosine.api.main import app
    client = TestClient(app)
    response = client.post("/graphs", json={"name": "test", "llm_config": {}})
    assert response.status_code in (401, 422)


def test_get_graphs_with_master_key_returns_all() -> None:
    import os
    os.environ["MASTER_KEY"] = "secret"
    with patch("mnemosine.api.routers.graphs.fetch_all",
               new_callable=AsyncMock, return_value=[]) as mock_fetch:
        from mnemosine.api.main import app
        client = TestClient(app)
        response = client.get("/graphs", headers={"X-Master-Key": "secret"})
    assert response.status_code == 200
    assert response.json() == []


def test_get_graphs_without_any_key_returns_401() -> None:
    import os
    os.environ["MASTER_KEY"] = "secret"
    from mnemosine.api.main import app
    client = TestClient(app)
    response = client.get("/graphs")
    assert response.status_code == 401
```

**Step 2: Esegui — atteso FAIL (graphs ancora usa vecchia auth)**

```bash
MASTER_KEY=secret uv run pytest tests/unit/test_api_routers.py::test_create_graph_requires_master_key tests/unit/test_api_routers.py::test_get_graphs_with_master_key_returns_all -v
```

**Step 3: Riscrivi `mnemosine/api/routers/graphs.py`**

```python
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import require_permission, validate_master_key
from mnemosine.db.age import create_graph, drop_graph
from mnemosine.db.postgres import execute, fetch_all, fetch_one
from mnemosine.models.graph import LLMConfig

router = APIRouter(prefix="/graphs", tags=["graphs"])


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
                        "api_key": "sk-...",
                    },
                    "embedding": {
                        "provider": "openai",
                        "base_url": "https://api.openai.com/v1",
                        "model": "text-embedding-3-small",
                        "api_key": "sk-...",
                    },
                },
            }
        }
    }


@router.get("")
async def list_graphs(
    x_master_key: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
) -> list[dict[str, object]]:
    """List graphs. Master key → all graphs. API key → accessible graphs only."""
    from mnemosine.config import settings

    if x_master_key is not None:
        if x_master_key != settings.master_key:
            raise HTTPException(status_code=401, detail="Invalid master key")
        rows = await fetch_all(
            "SELECT id, name, created_at FROM mnemosine_mgmt.graphs ORDER BY created_at DESC"
        )
        return [dict(r) for r in rows]

    if x_api_key is not None:
        rows = await fetch_all(
            """
            SELECT DISTINCT g.id, g.name, g.created_at
            FROM mnemosine_mgmt.graphs g
            JOIN mnemosine_mgmt.role_bindings rb ON rb.graph_id = g.id
            WHERE rb.api_key = $1
            ORDER BY g.created_at DESC
            """,
            x_api_key,
        )
        return [dict(r) for r in rows]

    raise HTTPException(status_code=401, detail="Provide X-Master-Key or X-Api-Key")


@router.post("", status_code=201, dependencies=[Depends(validate_master_key)])
async def create_graph_endpoint(body: CreateGraphRequest) -> dict[str, str]:
    """Create a new knowledge graph."""
    graph_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.graphs (id, name, llm_config) VALUES ($1, $2, $3)",
        graph_id,
        body.name,
        body.llm_config.model_dump(),
    )
    await create_graph(graph_id)
    return {"graph_id": graph_id}


@router.get("/{graph_id}", dependencies=[Depends(require_permission("read"))])
async def get_graph(graph_id: str) -> dict[str, object]:
    """Get graph metadata. Requires read permission."""
    row = await fetch_one(
        "SELECT id, name, created_at FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Graph not found")
    return dict(row)


@router.delete("/{graph_id}", status_code=204, dependencies=[Depends(validate_master_key)])
async def delete_graph(graph_id: str) -> None:
    """Delete a graph and all its data."""
    await drop_graph(graph_id)
    await execute("DELETE FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id)
```

**Step 4: Esegui — atteso PASS**

```bash
MASTER_KEY=secret uv run pytest tests/unit/test_api_routers.py -v
```

**Step 5: Commit**

```bash
git add mnemosine/api/routers/graphs.py tests/unit/test_api_routers.py
git commit -m "feat: graphs router — master key, dual GET, typed LLMConfig, remove api-key subroutes"
```

---

### Task 9: Aggiorna ontology.py, ingest.py, query.py

**Files:**
- Modify: `mnemosine/api/routers/ontology.py`
- Modify: `mnemosine/api/routers/ingest.py`
- Modify: `mnemosine/api/routers/query.py`

Sostituire `validate_api_key` con `require_permission` in tutti i router.
Per `GET /jobs/{job_id}`, il check non può usare `require_permission` (non ha `graph_id` nel path): si usa `check_permission` inline dopo aver caricato il job.

**Step 1: Aggiorna `mnemosine/api/routers/ontology.py`**

```python
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import require_permission
from mnemosine.db.postgres import execute, fetch_one
from mnemosine.models.ontology import Ontology

router = APIRouter(prefix="/graphs", tags=["ontology"])


class OntologyUploadRequest(BaseModel):
    yaml_content: str


@router.put("/{graph_id}/ontology", dependencies=[Depends(require_permission("write"))])
async def upload_ontology(
    graph_id: str,
    body: OntologyUploadRequest,
) -> dict[str, str]:
    """Upload or replace the ontology for a graph. Requires write permission."""
    try:
        Ontology.from_yaml(body.yaml_content)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    await execute(
        """INSERT INTO mnemosine_mgmt.ontologies (graph_id, yaml_content, updated_at)
           VALUES ($1, $2, now())
           ON CONFLICT (graph_id) DO UPDATE
           SET yaml_content = EXCLUDED.yaml_content, updated_at = now()""",
        graph_id,
        body.yaml_content,
    )
    return {"status": "ok"}


@router.get("/{graph_id}/ontology", dependencies=[Depends(require_permission("read"))])
async def get_ontology(graph_id: str) -> dict[str, object]:
    """Get the current ontology for a graph. Requires read permission."""
    row = await fetch_one(
        "SELECT yaml_content, updated_at FROM mnemosine_mgmt.ontologies WHERE graph_id=$1",
        graph_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="No ontology found")
    return dict(row)
```

**Step 2: Aggiorna `mnemosine/api/routers/ingest.py`**

```python
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from mnemosine.api.deps import check_permission, require_permission
from mnemosine.db.postgres import execute, fetch_one
from mnemosine.ingestion.pipeline import ingest_task

router = APIRouter(tags=["ingestion"])


class IngestRequest(BaseModel):
    text: str
    metadata: dict[str, object] = {}


@router.post(
    "/graphs/{graph_id}/ingest",
    status_code=202,
    dependencies=[Depends(require_permission("write"))],
)
async def ingest(
    graph_id: str,
    body: IngestRequest,
) -> dict[str, str]:
    """Start an asynchronous ingestion job. Requires write permission."""
    graph_row = await fetch_one(
        "SELECT llm_config FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if graph_row is None:
        raise HTTPException(status_code=404, detail="Graph not found")

    job_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.ingestion_jobs (id, graph_id) VALUES ($1, $2)",
        job_id,
        graph_id,
    )
    ingest_task.delay(graph_id, body.text, dict(graph_row["llm_config"]), job_id)
    return {"job_id": job_id}


@router.get("/jobs/{job_id}")
async def get_job(
    job_id: str,
    x_api_key: str = Header(),
) -> dict[str, object]:
    """Get the status of an ingestion job. Requires write permission on the job's graph."""
    row = await fetch_one(
        """SELECT id, graph_id, status, created_at, completed_at, result, error
           FROM mnemosine_mgmt.ingestion_jobs WHERE id=$1""",
        job_id,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")

    await check_permission(x_api_key, str(row["graph_id"]), "write")
    return dict(row)
```

**Step 3: Aggiorna `mnemosine/api/routers/query.py`**

```python
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from mnemosine.api.deps import require_permission
from mnemosine.db.postgres import fetch_one
from mnemosine.models.query import QueryRequest, QueryResponse
from mnemosine.retrieval.formatters.registry import formatter_registry
from mnemosine.retrieval.pipeline import run_retrieval

router = APIRouter(prefix="/graphs", tags=["query"])


@router.post(
    "/{graph_id}/query",
    response_model=QueryResponse,
    dependencies=[Depends(require_permission("read"))],
)
async def query_graph(
    graph_id: str,
    body: QueryRequest,
) -> QueryResponse:
    """Query a knowledge graph. Requires read permission."""
    graph_row = await fetch_one(
        "SELECT llm_config FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if graph_row is None:
        raise HTTPException(status_code=404, detail="Graph not found")

    if body.output_format not in formatter_registry.list_formats():
        raise HTTPException(
            status_code=422,
            detail=(
                f"Unknown output_format '{body.output_format}'. "
                f"Available: {formatter_registry.list_formats()}"
            ),
        )

    return await run_retrieval(
        graph_id=graph_id,
        request=body,
        llm_config_dict=dict(graph_row["llm_config"]),
    )


@router.get(
    "/{graph_id}/query/formats",
    dependencies=[Depends(require_permission("read"))],
)
async def list_formats(graph_id: str) -> dict[str, list[str]]:
    """List available output formats. Requires read permission."""
    return {"formats": formatter_registry.list_formats()}
```

**Step 4: Esegui tutta la suite unit**

```bash
MASTER_KEY=secret uv run pytest tests/unit/ -v
```
Expected: tutti i test passano (incluso `test_query_formats_returns_list` che va aggiornato al nuovo schema auth — vedi Step 5)

**Step 5: Aggiorna `test_query_formats_returns_list` in `tests/unit/test_api_routers.py`**

Il test esistente usa `validate_api_key` (rimosso). Sostituiscilo:

```python
def test_query_formats_returns_list() -> None:
    import os
    os.environ["MASTER_KEY"] = "secret"
    from mnemosine.api.main import app
    client = TestClient(app)
    with patch("mnemosine.api.deps.fetch_all", new_callable=AsyncMock,
               return_value=[{"permissions": ["read"]}]):
        response = client.get(
            "/graphs/test-uuid/query/formats",
            headers={"X-Api-Key": "test-key"},
        )
    assert response.status_code == 200
    data = response.json()
    assert "formats" in data
    assert "json" in data["formats"]
```

**Step 6: Esegui — atteso tutti PASS**

```bash
MASTER_KEY=secret uv run pytest tests/unit/ -v
```

**Step 7: Commit**

```bash
git add mnemosine/api/routers/ontology.py mnemosine/api/routers/ingest.py \
        mnemosine/api/routers/query.py tests/unit/test_api_routers.py
git commit -m "feat: migrate ontology, ingest, query routers to require_permission RBAC"
```

---

### Task 10: main.py — registra tutti i nuovi router

**Files:**
- Modify: `mnemosine/api/main.py`

**Step 1: Riscrivi `mnemosine/api/main.py`**

```python
from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

from mnemosine.api.routers import graphs, ingest, ontology, query
from mnemosine.api.routers import api_keys, role_bindings, roles
from mnemosine.db.postgres import close_pool, get_pool

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage the asyncpg connection pool lifecycle."""
    await get_pool()
    logger.info("app.started")
    yield
    await close_pool()
    logger.info("app.stopped")


app = FastAPI(title="Mnemosine", version="0.1.0", lifespan=lifespan)

app.include_router(graphs.router)
app.include_router(ontology.router)
app.include_router(ingest.router)
app.include_router(query.router)
app.include_router(api_keys.router)
app.include_router(roles.router)
app.include_router(role_bindings.router)


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness check."""
    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict[str, str]:
    """Readiness check — verifies DB connectivity."""
    from fastapi import HTTPException

    try:
        pool = await get_pool()
        await pool.fetchval("SELECT 1")
        return {"status": "ok"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
```

**Step 2: Esegui tutta la suite**

```bash
MASTER_KEY=secret uv run pytest tests/unit/ -v
```
Expected: tutti i test passano.

**Step 3: Commit**

```bash
git add mnemosine/api/main.py
git commit -m "feat: register all RBAC routers in FastAPI app"
```

---

### Task 11: Pulizia — rimuovi validate_api_key da import residui, mypy + ruff

**Files:**
- Verify: tutti i file dell'app

**Step 1: Verifica che non ci siano riferimenti a `validate_api_key`**

```bash
grep -r "validate_api_key" mnemosine/ tests/
```
Expected: nessun output.

**Step 2: Esegui mypy**

```bash
MASTER_KEY=secret uv run mypy mnemosine/
```
Expected: `Success: no issues found`

**Step 3: Esegui ruff**

```bash
uv run ruff check .
```
Expected: `All checks passed!`

**Step 4: Esegui tutta la suite — conferma finale**

```bash
MASTER_KEY=secret uv run pytest tests/unit/ -v
```
Expected: tutti i test passano.

**Step 5: Commit**

```bash
git add -A
git commit -m "chore: cleanup — remove validate_api_key, all linting passes"
```
