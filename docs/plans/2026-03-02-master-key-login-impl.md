# Master Key Login — Admin UI Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Aggiungere un toggle API Key / Master Key nel login dell'admin UI, con supporto backend per bypass del check permessi con master key.

**Architecture:** Toggle Segmented nel `LoginPage`, `authType` nello stato auth, header condizionale nel client, bypass `require_permission` nel backend.

**Tech Stack:** React + Ant Design (Segmented), TypeScript, FastAPI, pytest

---

### Task 1: Backend — `require_permission` bypass per master key

`GET /graphs` già supporta master key. Le route che usano `require_permission` (query, cypher, schema) no.

**Files:**
- Modify: `mnemosine/api/deps.py:55-71`
- Test: `tests/unit/test_auth.py`

**Step 1: Scrivi il test fallente**

In `tests/unit/test_auth.py`, aggiungi dopo il blocco `# ── require_permission`:

```python
@pytest.mark.asyncio
async def test_require_permission_bypasses_with_valid_master_key() -> None:
    from unittest.mock import AsyncMock, MagicMock, patch

    from mnemosine.api.deps import require_permission

    request = MagicMock()
    request.path_params = {"graph_id": "graph-uuid"}
    dep = require_permission("read")
    with patch("mnemosine.api.deps.settings") as mock_settings:
        mock_settings.master_key = "master-secret"
        # master key fornita → nessun check sul DB
        await dep(request, x_master_key="master-secret", x_api_key=None)  # must not raise


@pytest.mark.asyncio
async def test_require_permission_rejects_invalid_master_key() -> None:
    from unittest.mock import MagicMock, patch

    from fastapi import HTTPException

    from mnemosine.api.deps import require_permission

    request = MagicMock()
    request.path_params = {"graph_id": "graph-uuid"}
    dep = require_permission("read")
    with patch("mnemosine.api.deps.settings") as mock_settings:
        mock_settings.master_key = "master-secret"
        with pytest.raises(HTTPException) as exc_info:
            await dep(request, x_master_key="wrong-key", x_api_key=None)
        assert exc_info.value.status_code == 401
```

**Step 2: Esegui i test per verificare che falliscano**

```bash
uv run pytest tests/unit/test_auth.py::test_require_permission_bypasses_with_valid_master_key tests/unit/test_auth.py::test_require_permission_rejects_invalid_master_key -v
```

Atteso: FAIL — `_dep` non ha il parametro `x_master_key`.

**Step 3: Aggiorna `require_permission` in `mnemosine/api/deps.py`**

Sostituisci la funzione `require_permission` (righe 55-71) con:

```python
def require_permission(permission: str) -> Callable[..., Coroutine[Any, Any, None]]:
    """Return a FastAPI dependency that checks the API key against graph_id from the URL path.

    If a valid X-Master-Key is provided, the role binding check is bypassed entirely.

    Args:
        permission: Required permission ('read', 'write', or 'admin').

    Returns:
        An async FastAPI dependency function.
    """

    async def _dep(
        request: Request,
        x_master_key: str | None = Header(default=None),
        x_api_key: str | None = Header(default=None),
    ) -> None:
        if x_master_key is not None:
            if x_master_key != settings.master_key:
                raise HTTPException(status_code=401, detail="Invalid master key")
            return
        if x_api_key is None:
            raise HTTPException(status_code=401, detail="Provide X-Master-Key or X-Api-Key")
        graph_id = request.path_params.get("graph_id")
        if not graph_id:
            raise HTTPException(status_code=500, detail="graph_id path parameter missing")
        await check_permission(x_api_key, graph_id, permission)

    return _dep
```

**Step 4: Verifica che i test passino**

```bash
uv run pytest tests/unit/test_auth.py -v
```

Atteso: tutti PASS.

**Step 5: Lint**

```bash
task lint
```

Atteso: nessun errore.

**Step 6: Commit**

```bash
git add mnemosine/api/deps.py tests/unit/test_auth.py
git commit -m "feat: bypass require_permission with valid X-Master-Key"
```

---

### Task 2: Frontend — `ApiClient` supporta `authType`

**Files:**
- Modify: `admin-ui/src/api/client.ts`
- Test: `admin-ui/src/__tests__/api-client.test.ts`

**Step 1: Scrivi i test fallenti**

In `admin-ui/src/__tests__/api-client.test.ts`, aggiungi:

```typescript
it("sends X-Master-Key header when authType is master_key", async () => {
  const masterClient = new ApiClient("master-secret", "master_key");
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify([]), { status: 200 }),
  );
  await masterClient.listGraphs();
  expect(spy).toHaveBeenCalledWith(
    "/graphs",
    expect.objectContaining({
      headers: expect.objectContaining({ "X-Master-Key": "master-secret" }),
    }),
  );
  expect(spy).not.toHaveBeenCalledWith(
    "/graphs",
    expect.objectContaining({
      headers: expect.objectContaining({ "X-API-Key": "master-secret" }),
    }),
  );
});

it("sends X-API-Key header when authType is api_key (default)", async () => {
  const apiClient = new ApiClient("api-key-value", "api_key");
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify([]), { status: 200 }),
  );
  await apiClient.listGraphs();
  expect(spy).toHaveBeenCalledWith(
    "/graphs",
    expect.objectContaining({
      headers: expect.objectContaining({ "X-API-Key": "api-key-value" }),
    }),
  );
});
```

**Step 2: Esegui i test per verificare che falliscano**

```bash
cd admin-ui && npx vitest run src/__tests__/api-client.test.ts
```

Atteso: FAIL.

**Step 3: Aggiorna `ApiClient` in `admin-ui/src/api/client.ts`**

```typescript
import type {
  GraphSummary,
  QueryRequest,
  QueryResponse,
  CypherQueryRequest,
  CypherQueryResponse,
  GraphSchema,
} from "./types";

export type AuthType = "api_key" | "master_key";

export class ApiClient {
  private key: string;
  private authType: AuthType;

  constructor(key: string, authType: AuthType = "api_key") {
    this.key = key;
    this.authType = authType;
  }

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const authHeader =
      this.authType === "master_key"
        ? { "X-Master-Key": this.key }
        : { "X-API-Key": this.key };

    const resp = await fetch(path, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...authHeader,
        ...init?.headers,
      },
    });
    if (!resp.ok) {
      const body = await resp.text();
      throw new Error(`${resp.status}: ${body}`);
    }
    return resp.json();
  }

  listGraphs(): Promise<GraphSummary[]> {
    return this.request("/graphs");
  }

  query(graphId: string, body: QueryRequest): Promise<QueryResponse> {
    return this.request(`/graphs/${graphId}/query`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  }

  cypherQuery(graphId: string, body: CypherQueryRequest): Promise<CypherQueryResponse> {
    return this.request(`/graphs/${graphId}/query/cypher`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  }

  getSchema(graphId: string): Promise<GraphSchema> {
    return this.request(`/graphs/${graphId}/schema`);
  }
}
```

**Step 4: Verifica che i test passino**

```bash
cd admin-ui && npx vitest run src/__tests__/api-client.test.ts
```

Atteso: tutti PASS.

**Step 5: Commit**

```bash
git add admin-ui/src/api/client.ts admin-ui/src/__tests__/api-client.test.ts
git commit -m "feat(admin-ui): ApiClient accepts authType to send correct auth header"
```

---

### Task 3: Frontend — `useAuth` aggiunge `authType`

**Files:**
- Modify: `admin-ui/src/hooks/useAuth.tsx`

Nessun test unitario dedicato a `useAuth` nel progetto — il comportamento è verificato indirettamente dai test di integrazione/rendering. Aggiorna direttamente.

**Step 1: Aggiorna `useAuth.tsx`**

```typescript
import { createContext, useContext, useState, useMemo, type ReactNode } from "react";
import { ApiClient, type AuthType } from "../api/client";

interface AuthState {
  apiKey: string | null;
  authType: AuthType;
  client: ApiClient | null;
  login: (key: string, authType: AuthType) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [apiKey, setApiKey] = useState<string | null>(
    () => sessionStorage.getItem("apiKey"),
  );
  const [authType, setAuthType] = useState<AuthType>(
    () => (sessionStorage.getItem("authType") as AuthType) ?? "api_key",
  );

  const client = useMemo(
    () => (apiKey ? new ApiClient(apiKey, authType) : null),
    [apiKey, authType],
  );

  const login = (key: string, type: AuthType) => {
    sessionStorage.setItem("apiKey", key);
    sessionStorage.setItem("authType", type);
    setApiKey(key);
    setAuthType(type);
  };

  const logout = () => {
    sessionStorage.removeItem("apiKey");
    sessionStorage.removeItem("authType");
    setApiKey(null);
    setAuthType("api_key");
  };

  return (
    <AuthContext.Provider value={{ apiKey, authType, client, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
```

**Step 2: Aggiorna `App.tsx` per passare `authType` a `onLogin`**

Cerca in `admin-ui/src/App.tsx` il punto dove viene usato `login` e aggiorna la firma. La chiamata attuale sarà tipo:
```typescript
<LoginPage onLogin={login} />
```
che ora passerà anche `authType` — questo funziona perché aggiorniamo `LoginPage` nel prossimo task. Controlla e aggiorna la prop `onLogin` in `App.tsx`:

```typescript
// In App.tsx, la prop interface di LoginPage cambierà nel task 4.
// Nessuna modifica necessaria qui se onLogin viene passato direttamente.
```

**Step 3: Verifica che la build TypeScript non abbia errori**

```bash
cd admin-ui && npx tsc --noEmit
```

Atteso: errori su `LoginPage` (firma `onLogin` non aggiornata) — normale, si risolve nel task 4.

**Step 4: Commit**

```bash
git add admin-ui/src/hooks/useAuth.tsx
git commit -m "feat(admin-ui): useAuth stores authType in state and sessionStorage"
```

---

### Task 4: Frontend — `LoginPage` toggle API Key / Master Key

**Files:**
- Modify: `admin-ui/src/pages/LoginPage.tsx`
- Test: `admin-ui/src/__tests__/LoginPage.test.tsx`

**Step 1: Scrivi i test fallenti**

Sostituisci il contenuto di `admin-ui/src/__tests__/LoginPage.test.tsx`:

```typescript
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import LoginPage from "../pages/LoginPage";
import type { AuthType } from "../api/client";

describe("LoginPage", () => {
  it("renders the auth type toggle and login button", () => {
    render(<LoginPage onLogin={vi.fn()} />);
    expect(screen.getByText(/api key/i)).toBeInTheDocument();
    expect(screen.getByText(/master key/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /login/i })).toBeInTheDocument();
  });

  it("calls onLogin with key and api_key type by default", async () => {
    const onLogin = vi.fn();
    render(<LoginPage onLogin={onLogin} />);
    const input = screen.getByPlaceholderText(/api key/i);
    await userEvent.type(input, "my-api-key");
    await userEvent.click(screen.getByRole("button", { name: /login/i }));
    expect(onLogin).toHaveBeenCalledWith("my-api-key", "api_key");
  });

  it("calls onLogin with master_key type when toggle is switched", async () => {
    const onLogin = vi.fn();
    render(<LoginPage onLogin={onLogin} />);
    await userEvent.click(screen.getByText(/master key/i));
    const input = screen.getByPlaceholderText(/master key/i);
    await userEvent.type(input, "my-master-key");
    await userEvent.click(screen.getByRole("button", { name: /login/i }));
    expect(onLogin).toHaveBeenCalledWith("my-master-key", "master_key");
  });

  it("disables button when input is empty", () => {
    render(<LoginPage onLogin={vi.fn()} />);
    expect(screen.getByRole("button", { name: /login/i })).toBeDisabled();
  });
});
```

**Step 2: Esegui i test per verificare che falliscano**

```bash
cd admin-ui && npx vitest run src/__tests__/LoginPage.test.tsx
```

Atteso: FAIL.

**Step 3: Aggiorna `LoginPage.tsx`**

```typescript
import { useState } from "react";
import { Input, Button, Card, Typography, Segmented } from "antd";
import { KeyOutlined } from "@ant-design/icons";
import type { AuthType } from "../api/client";

interface Props {
  onLogin: (key: string, authType: AuthType) => void;
}

export default function LoginPage({ onLogin }: Props) {
  const [authType, setAuthType] = useState<AuthType>("api_key");
  const [key, setKey] = useState("");

  const handleSubmit = () => {
    if (key.trim()) onLogin(key.trim(), authType);
  };

  const placeholder = authType === "api_key" ? "API Key" : "Master Key";

  return (
    <div style={{ display: "flex", justifyContent: "center", alignItems: "center", minHeight: "100vh" }}>
      <Card style={{ width: 400 }}>
        <Typography.Title level={3} style={{ textAlign: "center" }}>
          Mnemosine Admin
        </Typography.Title>
        <Segmented
          block
          options={[
            { label: "API Key", value: "api_key" },
            { label: "Master Key", value: "master_key" },
          ]}
          value={authType}
          onChange={(val) => {
            setAuthType(val as AuthType);
            setKey("");
          }}
          style={{ marginBottom: 16 }}
        />
        <Input
          prefix={<KeyOutlined />}
          placeholder={placeholder}
          value={key}
          onChange={(e) => setKey(e.target.value)}
          onPressEnter={handleSubmit}
          style={{ marginBottom: 16 }}
        />
        <Button type="primary" block disabled={!key.trim()} onClick={handleSubmit}>
          Login
        </Button>
      </Card>
    </div>
  );
}
```

**Step 4: Verifica che i test passino**

```bash
cd admin-ui && npx vitest run src/__tests__/LoginPage.test.tsx
```

Atteso: tutti PASS.

**Step 5: Verifica TypeScript**

```bash
cd admin-ui && npx tsc --noEmit
```

Atteso: nessun errore.

**Step 6: Esegui tutti i test frontend**

```bash
cd admin-ui && npx vitest run
```

Atteso: tutti PASS.

**Step 7: Commit**

```bash
git add admin-ui/src/pages/LoginPage.tsx admin-ui/src/__tests__/LoginPage.test.tsx
git commit -m "feat(admin-ui): add API Key / Master Key toggle to login form"
```

---

### Task 5: Verifica finale

**Step 1: Esegui tutti i test Python**

```bash
task test
```

Atteso: tutti PASS.

**Step 2: Lint Python**

```bash
task lint
```

Atteso: nessun errore.

**Step 3: Esegui tutti i test frontend**

```bash
cd admin-ui && npx vitest run
```

Atteso: tutti PASS.
