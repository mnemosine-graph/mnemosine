# Admin UI Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build an interactive admin UI for Mnemosine that visualizes knowledge graphs, supports text and Cypher queries, and shows node/edge properties.

**Architecture:** React SPA embedded in the backend repo (`admin-ui/`), built with Vite, served by FastAPI as static files on `/admin`. The UI communicates with the existing REST API on the same origin. One new backend endpoint (`GET /graphs/{id}/schema`) provides graph metadata for Cypher autocomplete.

**Tech Stack:** React 18 + TypeScript, Ant Design, Cytoscape.js (react-cytoscapejs), CodeMirror 6, Vite, Vitest + React Testing Library

---

## Task 1: Backend — Schema Endpoint

**Files:**
- Create: `mnemosine/api/routers/schema.py`
- Modify: `mnemosine/api/main.py` (add router include)
- Create: `mnemosine/db/schema_queries.py`
- Test: `tests/unit/test_schema_router.py`

### Step 1: Write the failing test

```python
# tests/unit/test_schema_router.py
from __future__ import annotations

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from mnemosine.api.main import app

client = TestClient(app)

GRAPH_ID = "00000000-0000-0000-0000-000000000001"
HEADERS = {"x-api-key": "test-key"}


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.schema.get_graph_schema", new_callable=AsyncMock)
def test_schema_returns_classes_and_relations(
    mock_schema: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_schema.return_value = {
        "entity_classes": ["Person", "Organization"],
        "relation_types": ["WORKS_AT"],
        "properties": {
            "Person": ["name", "birth_year"],
            "Organization": ["name"],
        },
    }
    resp = client.get(f"/graphs/{GRAPH_ID}/schema", headers=HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["entity_classes"] == ["Person", "Organization"]
    assert data["relation_types"] == ["WORKS_AT"]
    assert "Person" in data["properties"]


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.schema.get_graph_schema", new_callable=AsyncMock)
def test_schema_empty_graph(
    mock_schema: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_schema.return_value = {
        "entity_classes": [],
        "relation_types": [],
        "properties": {},
    }
    resp = client.get(f"/graphs/{GRAPH_ID}/schema", headers=HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["entity_classes"] == []
```

### Step 2: Run test to verify it fails

Run: `uv run pytest tests/unit/test_schema_router.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'mnemosine.api.routers.schema'`

### Step 3: Implement schema queries

```python
# mnemosine/db/schema_queries.py
from __future__ import annotations

from mnemosine.db.age import age_execute, _graph_name


async def get_graph_schema(graph_id: str) -> dict:
    """Retrieve entity classes, relation types and properties from the graph.

    Args:
        graph_id: UUID of the knowledge graph.

    Returns:
        Dict with entity_classes, relation_types, and properties per class.
    """
    gn = _graph_name(graph_id)

    # Get all distinct vertex labels and their properties
    vertex_sql = (
        f"SELECT * FROM cypher('{gn}', $$ "
        "MATCH (n) RETURN labels(n) AS lbl, keys(n) AS props"
        " $$) AS (lbl agtype, props agtype)"
    )
    vertex_rows = await age_execute(vertex_sql)

    classes: dict[str, set[str]] = {}
    for row in vertex_rows:
        import json
        lbl_raw = str(row["lbl"]).rstrip("::vertex").strip('"')
        props_raw = str(row["props"])
        # labels(n) returns a list, props returns a list of key names
        try:
            labels = json.loads(lbl_raw)
            props = json.loads(props_raw)
        except (json.JSONDecodeError, TypeError):
            continue
        for label in labels:
            if label not in classes:
                classes[label] = set()
            classes[label].update(p for p in props if p not in ("id", "name"))

    # Get all distinct edge labels
    edge_sql = (
        f"SELECT * FROM cypher('{gn}', $$ "
        "MATCH ()-[r]->() RETURN DISTINCT type(r) AS rel"
        " $$) AS (rel agtype)"
    )
    edge_rows = await age_execute(edge_sql)

    relation_types: list[str] = []
    for row in edge_rows:
        rel = str(row["rel"]).strip('"')
        if rel:
            relation_types.append(rel)

    return {
        "entity_classes": sorted(classes.keys()),
        "relation_types": sorted(relation_types),
        "properties": {k: sorted(v) for k, v in classes.items()},
    }
```

**Note:** The exact AGE query syntax for `labels()`, `keys()`, and `type()` may need adjustment based on AGE's Cypher support. The existing `age.py` patterns show how agtype values are parsed — adapt `get_graph_schema` to use `agtype_to_str` or `json.loads` as needed. Test against the real DB during integration testing.

### Step 4: Implement the router

```python
# mnemosine/api/routers/schema.py
from __future__ import annotations

from fastapi import APIRouter, Depends

from mnemosine.api.deps import require_permission
from mnemosine.db.schema_queries import get_graph_schema

router = APIRouter(prefix="/graphs", tags=["schema"])


@router.get(
    "/{graph_id}/schema",
    dependencies=[Depends(require_permission("read"))],
)
async def graph_schema(graph_id: str) -> dict:
    """Return entity classes, relation types and properties for Cypher autocomplete.

    Args:
        graph_id: UUID of the knowledge graph.

    Returns:
        Schema dict with entity_classes, relation_types and properties.
    """
    return await get_graph_schema(graph_id)
```

### Step 5: Register router in main.py

Add to `mnemosine/api/main.py`:

```python
from mnemosine.api.routers import schema
# ... existing includes ...
app.include_router(schema.router)
```

### Step 6: Run tests

Run: `uv run pytest tests/unit/test_schema_router.py -v`
Expected: PASS

### Step 7: Lint and commit

```bash
task fix
git add mnemosine/api/routers/schema.py mnemosine/db/schema_queries.py mnemosine/api/main.py tests/unit/test_schema_router.py
git commit -m "feat: add graph schema endpoint for admin UI autocomplete"
```

---

## Task 2: Scaffold Admin UI Project

**Files:**
- Create: `admin-ui/` (entire Vite project)

### Step 1: Initialize Vite project

```bash
cd /Users/msourcenik/pj/mnemosine
npm create vite@latest admin-ui -- --template react-ts
cd admin-ui
```

### Step 2: Install dependencies

```bash
npm install antd @ant-design/icons cytoscape react-cytoscapejs codemirror @codemirror/lang-sql @codemirror/autocomplete @codemirror/view @codemirror/state @codemirror/commands @codemirror/language react-router-dom
npm install -D @types/cytoscape @types/react-cytoscapejs vitest @testing-library/react @testing-library/jest-dom @testing-library/user-event jsdom
```

### Step 3: Configure Vitest

Replace `admin-ui/vite.config.ts`:

```typescript
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "/admin/",
  server: {
    proxy: {
      "/graphs": "http://localhost:8000",
      "/health": "http://localhost:8000",
      "/api-keys": "http://localhost:8000",
      "/role-bindings": "http://localhost:8000",
    },
  },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: "./src/test-setup.ts",
  },
});
```

Create `admin-ui/src/test-setup.ts`:

```typescript
import "@testing-library/jest-dom";
```

### Step 4: Clean up boilerplate

Delete `admin-ui/src/App.css`, `admin-ui/src/index.css`, `admin-ui/src/assets/`. Replace `admin-ui/src/App.tsx`:

```tsx
function App() {
  return <div>Mnemosine Admin</div>;
}

export default App;
```

Replace `admin-ui/src/main.tsx`:

```tsx
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
```

### Step 5: Verify build works

```bash
cd admin-ui && npm run build && npm run dev -- --port 3000 &
# Verify http://localhost:3000/admin/ shows "Mnemosine Admin"
# Kill dev server
```

### Step 6: Add .gitignore entries

Ensure `admin-ui/node_modules/` is gitignored (Vite template includes its own `.gitignore`).

### Step 7: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add admin-ui/
git commit -m "feat: scaffold admin-ui with Vite, React, Ant Design, Cytoscape"
```

---

## Task 3: API Client Layer

**Files:**
- Create: `admin-ui/src/api/client.ts`
- Create: `admin-ui/src/api/types.ts`
- Test: `admin-ui/src/__tests__/api-client.test.ts`

### Step 1: Write types

```typescript
// admin-ui/src/api/types.ts

export interface GraphSummary {
  id: string;
  name: string;
  created_at: string;
}

export interface QueryOptions {
  max_hops?: number;
  top_k?: number;
  context_budget?: number;
}

export interface QueryRequest {
  query: string;
  strategy: "khop" | "hybrid" | "pcst";
  options: QueryOptions;
  generate: boolean;
  output_format: string;
}

export interface SubgraphEntity {
  id: string;
  name: string;
  class: string;
  properties: Record<string, unknown>;
}

export interface SubgraphRelation {
  relation: string;
  from_id: string;
  to_id: string;
}

export interface QueryResponse {
  answer: string | null;
  subgraph: {
    entities: SubgraphEntity[];
    relations: SubgraphRelation[];
  } | null;
  sources: string[];
}

export interface CypherQueryRequest {
  cypher: string;
  output_format: string;
}

export interface CypherQueryResponse {
  rows: Record<string, unknown>[];
  columns: string[];
  count: number;
  formatted: string | null;
}

export interface GraphSchema {
  entity_classes: string[];
  relation_types: string[];
  properties: Record<string, string[]>;
}
```

### Step 2: Write failing test

```typescript
// admin-ui/src/__tests__/api-client.test.ts
import { describe, it, expect, vi, beforeEach } from "vitest";
import { ApiClient } from "../api/client";

describe("ApiClient", () => {
  let client: ApiClient;

  beforeEach(() => {
    client = new ApiClient("test-api-key");
    vi.restoreAllMocks();
  });

  it("sends X-API-Key header on all requests", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );
    await client.listGraphs();
    expect(spy).toHaveBeenCalledWith(
      "/graphs",
      expect.objectContaining({
        headers: expect.objectContaining({ "X-API-Key": "test-api-key" }),
      }),
    );
  });

  it("throws on non-ok response", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response('{"detail":"forbidden"}', { status: 403 }),
    );
    await expect(client.listGraphs()).rejects.toThrow("403");
  });
});
```

### Step 3: Run test to verify it fails

```bash
cd admin-ui && npx vitest run src/__tests__/api-client.test.ts
```
Expected: FAIL — cannot import `ApiClient`

### Step 4: Implement client

```typescript
// admin-ui/src/api/client.ts
import type {
  GraphSummary,
  QueryRequest,
  QueryResponse,
  CypherQueryRequest,
  CypherQueryResponse,
  GraphSchema,
} from "./types";

export class ApiClient {
  private apiKey: string;

  constructor(apiKey: string) {
    this.apiKey = apiKey;
  }

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const resp = await fetch(path, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        "X-API-Key": this.apiKey,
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

### Step 5: Run test

```bash
cd admin-ui && npx vitest run src/__tests__/api-client.test.ts
```
Expected: PASS

### Step 6: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add admin-ui/src/api/ admin-ui/src/__tests__/api-client.test.ts
git commit -m "feat(admin-ui): add typed API client layer"
```

---

## Task 4: Auth Context + Login Page

**Files:**
- Create: `admin-ui/src/hooks/useAuth.tsx`
- Create: `admin-ui/src/pages/LoginPage.tsx`
- Test: `admin-ui/src/__tests__/LoginPage.test.tsx`

### Step 1: Write failing test

```typescript
// admin-ui/src/__tests__/LoginPage.test.tsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import LoginPage from "../pages/LoginPage";

describe("LoginPage", () => {
  it("renders api key input and login button", () => {
    render(<LoginPage onLogin={vi.fn()} />);
    expect(screen.getByPlaceholderText(/api key/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /login/i })).toBeInTheDocument();
  });

  it("calls onLogin with the entered key", async () => {
    const onLogin = vi.fn();
    render(<LoginPage onLogin={onLogin} />);
    const input = screen.getByPlaceholderText(/api key/i);
    await userEvent.type(input, "my-secret-key");
    await userEvent.click(screen.getByRole("button", { name: /login/i }));
    expect(onLogin).toHaveBeenCalledWith("my-secret-key");
  });

  it("disables button when input is empty", () => {
    render(<LoginPage onLogin={vi.fn()} />);
    expect(screen.getByRole("button", { name: /login/i })).toBeDisabled();
  });
});
```

### Step 2: Run test to verify it fails

```bash
cd admin-ui && npx vitest run src/__tests__/LoginPage.test.tsx
```
Expected: FAIL — module not found

### Step 3: Implement auth hook

```tsx
// admin-ui/src/hooks/useAuth.tsx
import { createContext, useContext, useState, useMemo, type ReactNode } from "react";
import { ApiClient } from "../api/client";

interface AuthState {
  apiKey: string | null;
  client: ApiClient | null;
  login: (key: string) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [apiKey, setApiKey] = useState<string | null>(
    () => sessionStorage.getItem("apiKey"),
  );

  const client = useMemo(
    () => (apiKey ? new ApiClient(apiKey) : null),
    [apiKey],
  );

  const login = (key: string) => {
    sessionStorage.setItem("apiKey", key);
    setApiKey(key);
  };

  const logout = () => {
    sessionStorage.removeItem("apiKey");
    setApiKey(null);
  };

  return (
    <AuthContext.Provider value={{ apiKey, client, login, logout }}>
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

### Step 4: Implement LoginPage

```tsx
// admin-ui/src/pages/LoginPage.tsx
import { useState } from "react";
import { Input, Button, Card, Typography } from "antd";
import { KeyOutlined } from "@ant-design/icons";

interface Props {
  onLogin: (key: string) => void;
}

export default function LoginPage({ onLogin }: Props) {
  const [key, setKey] = useState("");

  const handleSubmit = () => {
    if (key.trim()) onLogin(key.trim());
  };

  return (
    <div style={{ display: "flex", justifyContent: "center", alignItems: "center", minHeight: "100vh" }}>
      <Card style={{ width: 400 }}>
        <Typography.Title level={3} style={{ textAlign: "center" }}>
          Mnemosine Admin
        </Typography.Title>
        <Input
          prefix={<KeyOutlined />}
          placeholder="API Key"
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

### Step 5: Run test

```bash
cd admin-ui && npx vitest run src/__tests__/LoginPage.test.tsx
```
Expected: PASS

### Step 6: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add admin-ui/src/hooks/useAuth.tsx admin-ui/src/pages/LoginPage.tsx admin-ui/src/__tests__/LoginPage.test.tsx
git commit -m "feat(admin-ui): add auth context and login page"
```

---

## Task 5: App Layout + Routing

**Files:**
- Create: `admin-ui/src/components/layout/AppLayout.tsx`
- Create: `admin-ui/src/pages/GraphExplorer.tsx` (stub)
- Modify: `admin-ui/src/App.tsx`

### Step 1: Implement AppLayout

```tsx
// admin-ui/src/components/layout/AppLayout.tsx
import { Layout, Select, Button, Typography } from "antd";
import { LogoutOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";
import { useAuth } from "../../hooks/useAuth";
import type { GraphSummary } from "../../api/types";

const { Header, Content } = Layout;

interface Props {
  children: React.ReactNode;
  selectedGraph: string | null;
  onGraphChange: (graphId: string) => void;
}

export default function AppLayout({ children, selectedGraph, onGraphChange }: Props) {
  const { client, logout } = useAuth();
  const [graphs, setGraphs] = useState<GraphSummary[]>([]);

  useEffect(() => {
    client?.listGraphs().then(setGraphs).catch(console.error);
  }, [client]);

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Header style={{ display: "flex", alignItems: "center", gap: 16, padding: "0 24px" }}>
        <Typography.Text strong style={{ color: "#fff", fontSize: 16 }}>
          Mnemosine
        </Typography.Text>
        <Select
          placeholder="Select graph"
          value={selectedGraph ?? undefined}
          onChange={onGraphChange}
          style={{ width: 300 }}
          options={graphs.map((g) => ({ label: g.name, value: g.id }))}
        />
        <div style={{ flex: 1 }} />
        <Button icon={<LogoutOutlined />} type="text" style={{ color: "#fff" }} onClick={logout}>
          Logout
        </Button>
      </Header>
      <Content style={{ padding: 0 }}>{children}</Content>
    </Layout>
  );
}
```

### Step 2: Create GraphExplorer stub

```tsx
// admin-ui/src/pages/GraphExplorer.tsx
import { Typography } from "antd";

interface Props {
  graphId: string;
}

export default function GraphExplorer({ graphId }: Props) {
  return (
    <div style={{ padding: 24 }}>
      <Typography.Text>Graph Explorer for {graphId}</Typography.Text>
    </div>
  );
}
```

### Step 3: Wire up App.tsx

```tsx
// admin-ui/src/App.tsx
import { useState } from "react";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import LoginPage from "./pages/LoginPage";
import AppLayout from "./components/layout/AppLayout";
import GraphExplorer from "./pages/GraphExplorer";

function AppContent() {
  const { apiKey, login } = useAuth();
  const [selectedGraph, setSelectedGraph] = useState<string | null>(null);

  if (!apiKey) {
    return <LoginPage onLogin={login} />;
  }

  return (
    <AppLayout selectedGraph={selectedGraph} onGraphChange={setSelectedGraph}>
      {selectedGraph ? (
        <GraphExplorer graphId={selectedGraph} />
      ) : (
        <div style={{ padding: 24, textAlign: "center", color: "#999", marginTop: 100 }}>
          Select a graph to start exploring
        </div>
      )}
    </AppLayout>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  );
}
```

### Step 4: Verify build

```bash
cd admin-ui && npm run build
```
Expected: Build succeeds

### Step 5: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add admin-ui/src/components/layout/AppLayout.tsx admin-ui/src/pages/GraphExplorer.tsx admin-ui/src/App.tsx
git commit -m "feat(admin-ui): add app layout with graph selector and routing"
```

---

## Task 6: Cytoscape Graph Viewer

**Files:**
- Create: `admin-ui/src/components/graph/CytoscapeViewer.tsx`
- Create: `admin-ui/src/components/graph/graph-utils.ts`
- Test: `admin-ui/src/__tests__/graph-utils.test.ts`

### Step 1: Write failing test for data conversion

```typescript
// admin-ui/src/__tests__/graph-utils.test.ts
import { describe, it, expect } from "vitest";
import { subgraphToElements, cypherRowsToElements } from "../components/graph/graph-utils";

describe("subgraphToElements", () => {
  it("converts entities and relations to cytoscape elements", () => {
    const subgraph = {
      entities: [
        { id: "1", name: "Alice", class: "Person", properties: { age: 30 } },
        { id: "2", name: "ACME", class: "Organization", properties: {} },
      ],
      relations: [
        { relation: "WORKS_AT", from_id: "1", to_id: "2" },
      ],
    };
    const elements = subgraphToElements(subgraph);
    expect(elements).toHaveLength(3);
    expect(elements[0]).toEqual({
      data: { id: "1", label: "Alice", entityClass: "Person", properties: { age: 30 } },
    });
    expect(elements[2]).toEqual({
      data: { id: "1-WORKS_AT-2", source: "1", target: "2", label: "WORKS_AT" },
    });
  });
});

describe("cypherRowsToElements", () => {
  it("extracts nodes from cypher result objects with id and label", () => {
    const rows = [
      { n: { id: 42, label: "Person", properties: { name: "Bob" } } },
    ];
    const { nodes, edges, scalarRows } = cypherRowsToElements(rows);
    expect(nodes).toHaveLength(1);
    expect(nodes[0].data.label).toBe("Bob");
    expect(edges).toHaveLength(0);
    expect(scalarRows).toHaveLength(0);
  });

  it("treats rows without graph objects as scalar rows", () => {
    const rows = [{ count: 5, name: "test" }];
    const { nodes, edges, scalarRows } = cypherRowsToElements(rows);
    expect(nodes).toHaveLength(0);
    expect(scalarRows).toHaveLength(1);
  });
});
```

### Step 2: Run test to verify it fails

```bash
cd admin-ui && npx vitest run src/__tests__/graph-utils.test.ts
```
Expected: FAIL — module not found

### Step 3: Implement graph-utils

```typescript
// admin-ui/src/components/graph/graph-utils.ts
import type { SubgraphEntity, SubgraphRelation } from "../../api/types";
import type { ElementDefinition } from "cytoscape";

interface Subgraph {
  entities: SubgraphEntity[];
  relations: SubgraphRelation[];
}

export function subgraphToElements(subgraph: Subgraph): ElementDefinition[] {
  const elements: ElementDefinition[] = [];

  for (const e of subgraph.entities) {
    elements.push({
      data: {
        id: e.id,
        label: e.name,
        entityClass: e.class,
        properties: e.properties,
      },
    });
  }

  for (const r of subgraph.relations) {
    elements.push({
      data: {
        id: `${r.from_id}-${r.relation}-${r.to_id}`,
        source: r.from_id,
        target: r.to_id,
        label: r.relation,
      },
    });
  }

  return elements;
}

interface GraphObject {
  id: number | string;
  label: string;
  properties: Record<string, unknown>;
}

interface EdgeObject {
  id: number | string;
  label: string;
  start_id: number | string;
  end_id: number | string;
  properties?: Record<string, unknown>;
}

function isNode(val: unknown): val is GraphObject {
  return (
    typeof val === "object" &&
    val !== null &&
    "id" in val &&
    "label" in val &&
    "properties" in val &&
    !("start_id" in val)
  );
}

function isEdge(val: unknown): val is EdgeObject {
  return (
    typeof val === "object" &&
    val !== null &&
    "start_id" in val &&
    "end_id" in val &&
    "label" in val
  );
}

export function cypherRowsToElements(rows: Record<string, unknown>[]) {
  const nodesMap = new Map<string, ElementDefinition>();
  const edgesMap = new Map<string, ElementDefinition>();
  const scalarRows: Record<string, unknown>[] = [];

  for (const row of rows) {
    let hasGraphObj = false;
    for (const val of Object.values(row)) {
      if (isNode(val)) {
        hasGraphObj = true;
        const id = String(val.id);
        if (!nodesMap.has(id)) {
          nodesMap.set(id, {
            data: {
              id,
              label: (val.properties.name as string) ?? val.label,
              entityClass: val.label,
              properties: val.properties,
            },
          });
        }
      } else if (isEdge(val)) {
        hasGraphObj = true;
        const id = String(val.id);
        if (!edgesMap.has(id)) {
          edgesMap.set(id, {
            data: {
              id,
              source: String(val.start_id),
              target: String(val.end_id),
              label: val.label,
            },
          });
        }
      }
    }
    if (!hasGraphObj) {
      scalarRows.push(row);
    }
  }

  return {
    nodes: Array.from(nodesMap.values()),
    edges: Array.from(edgesMap.values()),
    scalarRows,
  };
}
```

### Step 4: Run test

```bash
cd admin-ui && npx vitest run src/__tests__/graph-utils.test.ts
```
Expected: PASS

### Step 5: Implement CytoscapeViewer

```tsx
// admin-ui/src/components/graph/CytoscapeViewer.tsx
import CytoscapeComponent from "react-cytoscapejs";
import type { Core, ElementDefinition, EventObject } from "cytoscape";
import { useRef, useCallback } from "react";
import { Select } from "antd";

const LAYOUT_OPTIONS = [
  { label: "Force-Directed (cose)", value: "cose" },
  { label: "Breadthfirst", value: "breadthfirst" },
  { label: "Circle", value: "circle" },
  { label: "Concentric", value: "concentric" },
  { label: "Grid", value: "grid" },
];

// Color palette for entity classes
const CLASS_COLORS = [
  "#1890ff", "#52c41a", "#fa8c16", "#eb2f96", "#722ed1",
  "#13c2c2", "#faad14", "#f5222d", "#2f54eb", "#a0d911",
];

function classColor(entityClass: string): string {
  let hash = 0;
  for (let i = 0; i < entityClass.length; i++) {
    hash = ((hash << 5) - hash + entityClass.charCodeAt(i)) | 0;
  }
  return CLASS_COLORS[Math.abs(hash) % CLASS_COLORS.length];
}

const STYLESHEET: cytoscape.Stylesheet[] = [
  {
    selector: "node",
    style: {
      label: "data(label)",
      "background-color": (ele: { data: (key: string) => string }) =>
        classColor(ele.data("entityClass") || "default"),
      color: "#333",
      "font-size": "12px",
      "text-valign": "bottom",
      "text-margin-y": 5,
      width: 40,
      height: 40,
    } as unknown as cytoscape.Css.Node,
  },
  {
    selector: "edge",
    style: {
      label: "data(label)",
      "curve-style": "bezier",
      "target-arrow-shape": "triangle",
      "font-size": "10px",
      color: "#999",
      "line-color": "#ccc",
      "target-arrow-color": "#ccc",
      width: 2,
    } as unknown as cytoscape.Css.Edge,
  },
  {
    selector: ":selected",
    style: {
      "border-width": 3,
      "border-color": "#1890ff",
    } as unknown as cytoscape.Css.Node,
  },
];

interface Props {
  elements: ElementDefinition[];
  layout: string;
  onLayoutChange: (layout: string) => void;
  onSelect: (data: Record<string, unknown> | null) => void;
}

export default function CytoscapeViewer({ elements, layout, onLayoutChange, onSelect }: Props) {
  const cyRef = useRef<Core | null>(null);

  const handleReady = useCallback(
    (cy: Core) => {
      cyRef.current = cy;
      cy.on("tap", "node, edge", (evt: EventObject) => {
        onSelect(evt.target.data());
      });
      cy.on("tap", (evt: EventObject) => {
        if (evt.target === cy) onSelect(null);
      });
    },
    [onSelect],
  );

  return (
    <div style={{ position: "relative", width: "100%", height: "100%" }}>
      <div style={{ position: "absolute", top: 12, right: 12, zIndex: 10 }}>
        <Select
          value={layout}
          onChange={onLayoutChange}
          options={LAYOUT_OPTIONS}
          style={{ width: 200 }}
          size="small"
        />
      </div>
      <CytoscapeComponent
        elements={elements}
        layout={{ name: layout }}
        stylesheet={STYLESHEET}
        style={{ width: "100%", height: "100%" }}
        cy={(cy) => handleReady(cy)}
      />
    </div>
  );
}
```

### Step 6: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add admin-ui/src/components/graph/ admin-ui/src/__tests__/graph-utils.test.ts
git commit -m "feat(admin-ui): add Cytoscape graph viewer with layout switcher"
```

---

## Task 7: Text Query Panel

**Files:**
- Create: `admin-ui/src/components/query/TextQueryPanel.tsx`
- Test: `admin-ui/src/__tests__/TextQueryPanel.test.tsx`

### Step 1: Write failing test

```tsx
// admin-ui/src/__tests__/TextQueryPanel.test.tsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import TextQueryPanel from "../components/query/TextQueryPanel";

describe("TextQueryPanel", () => {
  it("renders query input and strategy selector", () => {
    render(<TextQueryPanel onSubmit={vi.fn()} loading={false} />);
    expect(screen.getByPlaceholderText(/query/i)).toBeInTheDocument();
    expect(screen.getByText(/run query/i)).toBeInTheDocument();
  });

  it("calls onSubmit with query and options", async () => {
    const onSubmit = vi.fn();
    render(<TextQueryPanel onSubmit={onSubmit} loading={false} />);
    await userEvent.type(screen.getByPlaceholderText(/query/i), "Who is Einstein?");
    await userEvent.click(screen.getByText(/run query/i));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        query: "Who is Einstein?",
        strategy: "hybrid",
      }),
    );
  });

  it("disables button when loading", () => {
    render(<TextQueryPanel onSubmit={vi.fn()} loading={true} />);
    expect(screen.getByText(/running/i)).toBeDisabled();
  });
});
```

### Step 2: Run test to verify it fails

```bash
cd admin-ui && npx vitest run src/__tests__/TextQueryPanel.test.tsx
```

### Step 3: Implement TextQueryPanel

```tsx
// admin-ui/src/components/query/TextQueryPanel.tsx
import { useState } from "react";
import { Input, Select, InputNumber, Button, Space, Typography } from "antd";
import { SearchOutlined } from "@ant-design/icons";
import type { QueryRequest } from "../../api/types";

const STRATEGIES = [
  { label: "Hybrid (default)", value: "hybrid" },
  { label: "K-Hop", value: "khop" },
  { label: "PCST", value: "pcst" },
];

interface Props {
  onSubmit: (req: QueryRequest) => void;
  loading: boolean;
}

export default function TextQueryPanel({ onSubmit, loading }: Props) {
  const [query, setQuery] = useState("");
  const [strategy, setStrategy] = useState<"khop" | "hybrid" | "pcst">("hybrid");
  const [maxHops, setMaxHops] = useState(2);
  const [topK, setTopK] = useState(10);

  const handleSubmit = () => {
    if (!query.trim()) return;
    onSubmit({
      query: query.trim(),
      strategy,
      options: { max_hops: maxHops, top_k: topK },
      generate: false,
      output_format: "json",
    });
  };

  return (
    <Space direction="vertical" style={{ width: "100%" }} size="middle">
      <Input.TextArea
        placeholder="Enter your query..."
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        rows={3}
        onPressEnter={(e) => {
          if (!e.shiftKey) {
            e.preventDefault();
            handleSubmit();
          }
        }}
      />
      <div>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>Strategy</Typography.Text>
        <Select
          value={strategy}
          onChange={setStrategy}
          options={STRATEGIES}
          style={{ width: "100%" }}
          size="small"
        />
      </div>
      <Space>
        <div>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>Max hops</Typography.Text>
          <InputNumber min={1} max={5} value={maxHops} onChange={(v) => setMaxHops(v ?? 2)} size="small" />
        </div>
        <div>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>Top K</Typography.Text>
          <InputNumber min={1} max={50} value={topK} onChange={(v) => setTopK(v ?? 10)} size="small" />
        </div>
      </Space>
      <Button
        type="primary"
        icon={<SearchOutlined />}
        block
        onClick={handleSubmit}
        loading={loading}
        disabled={loading || !query.trim()}
      >
        {loading ? "Running..." : "Run Query"}
      </Button>
    </Space>
  );
}
```

### Step 4: Run test

```bash
cd admin-ui && npx vitest run src/__tests__/TextQueryPanel.test.tsx
```
Expected: PASS

### Step 5: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add admin-ui/src/components/query/TextQueryPanel.tsx admin-ui/src/__tests__/TextQueryPanel.test.tsx
git commit -m "feat(admin-ui): add text query panel with strategy selector"
```

---

## Task 8: CodeMirror Cypher Editor

**Files:**
- Create: `admin-ui/src/components/query/cypher-language.ts`
- Create: `admin-ui/src/components/query/CypherEditor.tsx`
- Test: `admin-ui/src/__tests__/cypher-language.test.ts`

### Step 1: Write failing test for autocomplete data

```typescript
// admin-ui/src/__tests__/cypher-language.test.ts
import { describe, it, expect } from "vitest";
import { buildCompletions } from "../components/query/cypher-language";

describe("buildCompletions", () => {
  it("includes cypher keywords", () => {
    const completions = buildCompletions({ entity_classes: [], relation_types: [], properties: {} });
    const labels = completions.map((c) => c.label);
    expect(labels).toContain("MATCH");
    expect(labels).toContain("WHERE");
    expect(labels).toContain("RETURN");
  });

  it("includes entity classes prefixed with colon", () => {
    const completions = buildCompletions({
      entity_classes: ["Person", "Org"],
      relation_types: [],
      properties: {},
    });
    const labels = completions.map((c) => c.label);
    expect(labels).toContain(":Person");
    expect(labels).toContain(":Org");
  });

  it("includes relation types", () => {
    const completions = buildCompletions({
      entity_classes: [],
      relation_types: ["WORKS_AT"],
      properties: {},
    });
    const labels = completions.map((c) => c.label);
    expect(labels).toContain(":WORKS_AT");
  });
});
```

### Step 2: Run test to verify it fails

```bash
cd admin-ui && npx vitest run src/__tests__/cypher-language.test.ts
```

### Step 3: Implement cypher-language

```typescript
// admin-ui/src/components/query/cypher-language.ts
import type { Completion } from "@codemirror/autocomplete";
import type { GraphSchema } from "../../api/types";

const CYPHER_KEYWORDS = [
  "MATCH", "WHERE", "RETURN", "WITH", "ORDER", "BY", "LIMIT", "SKIP",
  "OPTIONAL", "UNWIND", "AS", "AND", "OR", "NOT", "IN", "IS", "NULL",
  "TRUE", "FALSE", "DISTINCT", "CASE", "WHEN", "THEN", "ELSE", "END",
  "COUNT", "SUM", "AVG", "MIN", "MAX", "COLLECT", "EXISTS",
  "id", "labels", "type", "keys", "properties", "nodes", "relationships",
  "startNode", "endNode", "length", "size", "toString", "toInteger", "toFloat",
];

export function buildCompletions(schema: GraphSchema): Completion[] {
  const completions: Completion[] = [];

  for (const kw of CYPHER_KEYWORDS) {
    completions.push({ label: kw, type: "keyword" });
  }

  for (const cls of schema.entity_classes) {
    completions.push({ label: `:${cls}`, type: "type", detail: "entity class" });
  }

  for (const rel of schema.relation_types) {
    completions.push({ label: `:${rel}`, type: "type", detail: "relation type" });
  }

  for (const [cls, props] of Object.entries(schema.properties)) {
    for (const prop of props) {
      completions.push({ label: prop, type: "property", detail: cls });
    }
  }

  return completions;
}
```

### Step 4: Run test

```bash
cd admin-ui && npx vitest run src/__tests__/cypher-language.test.ts
```
Expected: PASS

### Step 5: Implement CypherEditor component

```tsx
// admin-ui/src/components/query/CypherEditor.tsx
import { useEffect, useRef, useState } from "react";
import { Button, Space } from "antd";
import { ThunderboltOutlined } from "@ant-design/icons";
import { EditorView, keymap } from "@codemirror/view";
import { EditorState } from "@codemirror/state";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { autocompletion, type CompletionContext } from "@codemirror/autocomplete";
import { syntaxHighlighting, defaultHighlightStyle } from "@codemirror/language";
import type { GraphSchema } from "../../api/types";
import { buildCompletions } from "./cypher-language";

interface Props {
  schema: GraphSchema | null;
  onSubmit: (cypher: string) => void;
  loading: boolean;
}

export default function CypherEditor({ schema, onSubmit, loading }: Props) {
  const editorRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef<EditorView | null>(null);
  const [cypher, setCypher] = useState("");

  useEffect(() => {
    if (!editorRef.current) return;

    const completions = schema ? buildCompletions(schema) : [];

    const cypherCompletion = (context: CompletionContext) => {
      const word = context.matchBefore(/[\w:.]*/);
      if (!word || (word.from === word.to && !context.explicit)) return null;
      return {
        from: word.from,
        options: completions,
        validFor: /^[\w:.]*$/,
      };
    };

    const view = new EditorView({
      parent: editorRef.current,
      state: EditorState.create({
        doc: cypher,
        extensions: [
          keymap.of([...defaultKeymap, ...historyKeymap]),
          history(),
          syntaxHighlighting(defaultHighlightStyle),
          autocompletion({ override: [cypherCompletion] }),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) {
              setCypher(update.state.doc.toString());
            }
          }),
          EditorView.theme({
            "&": { fontSize: "13px", border: "1px solid #d9d9d9", borderRadius: "6px" },
            ".cm-content": { padding: "8px", minHeight: "80px", fontFamily: "monospace" },
            "&.cm-focused": { outline: "none", borderColor: "#1890ff" },
          }),
        ],
      }),
    });

    viewRef.current = view;
    return () => view.destroy();
    // Intentionally only run on schema change to avoid recreating editor on every keystroke
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [schema]);

  const handleSubmit = () => {
    const text = viewRef.current?.state.doc.toString() ?? cypher;
    if (text.trim()) onSubmit(text.trim());
  };

  return (
    <Space direction="vertical" style={{ width: "100%" }} size="middle">
      <div ref={editorRef} />
      <Button
        type="primary"
        icon={<ThunderboltOutlined />}
        block
        onClick={handleSubmit}
        loading={loading}
        disabled={loading}
      >
        {loading ? "Running..." : "Run Cypher"}
      </Button>
    </Space>
  );
}
```

### Step 6: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add admin-ui/src/components/query/cypher-language.ts admin-ui/src/components/query/CypherEditor.tsx admin-ui/src/__tests__/cypher-language.test.ts
git commit -m "feat(admin-ui): add CodeMirror Cypher editor with autocomplete"
```

---

## Task 9: Detail Drawer

**Files:**
- Create: `admin-ui/src/components/graph/DetailDrawer.tsx`

### Step 1: Implement DetailDrawer

```tsx
// admin-ui/src/components/graph/DetailDrawer.tsx
import { Drawer, Descriptions, Tag, Typography } from "antd";

interface Props {
  data: Record<string, unknown> | null;
  onClose: () => void;
}

export default function DetailDrawer({ data, onClose }: Props) {
  if (!data) return null;

  const isEdge = "source" in data && "target" in data;
  const title = isEdge ? (data.label as string) : (data.label as string);
  const subtitle = isEdge ? "Relationship" : (data.entityClass as string);
  const properties = (data.properties as Record<string, unknown>) ?? {};

  return (
    <Drawer
      title={
        <div>
          <Typography.Text strong>{title}</Typography.Text>
          <br />
          <Tag color={isEdge ? "blue" : "green"}>{subtitle}</Tag>
        </div>
      }
      open={!!data}
      onClose={onClose}
      width={360}
    >
      {isEdge && (
        <Descriptions column={1} size="small" bordered style={{ marginBottom: 16 }}>
          <Descriptions.Item label="From">{data.source as string}</Descriptions.Item>
          <Descriptions.Item label="To">{data.target as string}</Descriptions.Item>
        </Descriptions>
      )}
      {Object.keys(properties).length > 0 && (
        <>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>Properties</Typography.Text>
          <Descriptions column={1} size="small" bordered style={{ marginTop: 8 }}>
            {Object.entries(properties).map(([key, val]) => (
              <Descriptions.Item key={key} label={key}>
                {typeof val === "object" ? JSON.stringify(val) : String(val)}
              </Descriptions.Item>
            ))}
          </Descriptions>
        </>
      )}
      {!isEdge && (
        <Descriptions column={1} size="small" bordered style={{ marginTop: 16 }}>
          <Descriptions.Item label="ID">{data.id as string}</Descriptions.Item>
        </Descriptions>
      )}
    </Drawer>
  );
}
```

### Step 2: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add admin-ui/src/components/graph/DetailDrawer.tsx
git commit -m "feat(admin-ui): add detail drawer for node and edge properties"
```

---

## Task 10: Wire Up GraphExplorer Page

**Files:**
- Modify: `admin-ui/src/pages/GraphExplorer.tsx`

### Step 1: Implement full GraphExplorer

```tsx
// admin-ui/src/pages/GraphExplorer.tsx
import { useState, useEffect, useCallback } from "react";
import { Tabs, Table, message, Spin } from "antd";
import type { ElementDefinition } from "cytoscape";
import { useAuth } from "../hooks/useAuth";
import type { QueryRequest, GraphSchema, CypherQueryResponse } from "../api/types";
import TextQueryPanel from "../components/query/TextQueryPanel";
import CypherEditor from "../components/query/CypherEditor";
import CytoscapeViewer from "../components/graph/CytoscapeViewer";
import DetailDrawer from "../components/graph/DetailDrawer";
import { subgraphToElements, cypherRowsToElements } from "../components/graph/graph-utils";

interface Props {
  graphId: string;
}

export default function GraphExplorer({ graphId }: Props) {
  const { client } = useAuth();
  const [elements, setElements] = useState<ElementDefinition[]>([]);
  const [scalarRows, setScalarRows] = useState<Record<string, unknown>[]>([]);
  const [scalarColumns, setScalarColumns] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [layout, setLayout] = useState("cose");
  const [selected, setSelected] = useState<Record<string, unknown> | null>(null);
  const [schema, setSchema] = useState<GraphSchema | null>(null);

  useEffect(() => {
    client?.getSchema(graphId).then(setSchema).catch(() => {});
  }, [client, graphId]);

  const handleTextQuery = useCallback(
    async (req: QueryRequest) => {
      if (!client) return;
      setLoading(true);
      setScalarRows([]);
      try {
        const resp = await client.query(graphId, req);
        if (resp.subgraph && typeof resp.subgraph === "object") {
          const sub = resp.subgraph as { entities: []; relations: [] };
          setElements(subgraphToElements(sub));
        } else {
          setElements([]);
        }
      } catch (err) {
        message.error(String(err));
      } finally {
        setLoading(false);
      }
    },
    [client, graphId],
  );

  const handleCypherQuery = useCallback(
    async (cypher: string) => {
      if (!client) return;
      setLoading(true);
      try {
        const resp: CypherQueryResponse = await client.cypherQuery(graphId, {
          cypher,
          output_format: "json",
        });
        const { nodes, edges, scalarRows: sRows } = cypherRowsToElements(resp.rows);
        if (nodes.length > 0 || edges.length > 0) {
          setElements([...nodes, ...edges]);
          setScalarRows(sRows);
        } else {
          setElements([]);
          setScalarRows(resp.rows);
        }
        setScalarColumns(resp.columns);
      } catch (err) {
        message.error(String(err));
      } finally {
        setLoading(false);
      }
    },
    [client, graphId],
  );

  const queryTabs = [
    {
      key: "text",
      label: "Text Query",
      children: <TextQueryPanel onSubmit={handleTextQuery} loading={loading} />,
    },
    {
      key: "cypher",
      label: "Cypher",
      children: <CypherEditor schema={schema} onSubmit={handleCypherQuery} loading={loading} />,
    },
  ];

  const tableColumns = scalarColumns.map((col) => ({
    title: col,
    dataIndex: col,
    key: col,
    render: (val: unknown) => (typeof val === "object" ? JSON.stringify(val) : String(val ?? "")),
  }));

  return (
    <div style={{ display: "flex", height: "calc(100vh - 64px)" }}>
      {/* Left panel */}
      <div style={{ width: 320, padding: 16, borderRight: "1px solid #f0f0f0", overflow: "auto" }}>
        <Tabs items={queryTabs} size="small" />
      </div>

      {/* Main canvas */}
      <div style={{ flex: 1, position: "relative" }}>
        <Spin spinning={loading} style={{ position: "absolute", top: "50%", left: "50%", zIndex: 10 }}>
          <div />
        </Spin>
        {elements.length > 0 ? (
          <CytoscapeViewer
            elements={elements}
            layout={layout}
            onLayoutChange={setLayout}
            onSelect={setSelected}
          />
        ) : (
          !loading && (
            <div style={{ display: "flex", justifyContent: "center", alignItems: "center", height: "100%", color: "#999" }}>
              Run a query to see the graph
            </div>
          )
        )}

        {/* Scalar results table */}
        {scalarRows.length > 0 && (
          <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, maxHeight: "40%", overflow: "auto", background: "#fff", borderTop: "1px solid #f0f0f0" }}>
            <Table
              dataSource={scalarRows.map((r, i) => ({ ...r, key: i }))}
              columns={tableColumns}
              size="small"
              pagination={{ pageSize: 20 }}
            />
          </div>
        )}
      </div>

      {/* Detail drawer */}
      <DetailDrawer data={selected} onClose={() => setSelected(null)} />
    </div>
  );
}
```

### Step 2: Verify build

```bash
cd admin-ui && npm run build
```
Expected: Build succeeds

### Step 3: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add admin-ui/src/pages/GraphExplorer.tsx
git commit -m "feat(admin-ui): wire up GraphExplorer with query panels, graph viewer, and drawer"
```

---

## Task 11: FastAPI Static Mount + Taskfile

**Files:**
- Modify: `mnemosine/api/main.py`
- Modify: `Taskfile.yml`

### Step 1: Add static file serving to main.py

Add to `mnemosine/api/main.py`, after all router includes:

```python
import os
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

# Serve admin UI static files
_admin_dist = Path(__file__).resolve().parent.parent.parent / "admin-ui" / "dist"

if _admin_dist.is_dir():
    app.mount("/admin/assets", StaticFiles(directory=_admin_dist / "assets"), name="admin-assets")

    @app.get("/admin/{full_path:path}")
    async def admin_spa(full_path: str) -> FileResponse:
        """Serve the admin SPA; fall back to index.html for client-side routing."""
        file = _admin_dist / full_path
        if file.is_file():
            return FileResponse(file)
        return FileResponse(_admin_dist / "index.html")

    @app.get("/admin")
    async def admin_root() -> FileResponse:
        return FileResponse(_admin_dist / "index.html")
```

### Step 2: Add Taskfile commands

Add to `Taskfile.yml`:

```yaml
  admin:dev:
    desc: Start admin UI dev server
    dir: admin-ui
    cmds:
      - npm run dev -- --port 3000

  admin:build:
    desc: Build admin UI for production
    dir: admin-ui
    cmds:
      - npm run build

  admin:install:
    desc: Install admin UI dependencies
    dir: admin-ui
    cmds:
      - npm install
```

### Step 3: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add mnemosine/api/main.py Taskfile.yml
git commit -m "feat: serve admin UI static files from FastAPI and add Taskfile commands"
```

---

## Task 12: Docker Integration

**Files:**
- Modify: `Dockerfile`

### Step 1: Add Node.js build stage

Update `Dockerfile` to a multi-stage build:

```dockerfile
# Stage 1: Build admin UI
FROM node:20-slim AS admin-build
WORKDIR /admin-ui
COPY admin-ui/package.json admin-ui/package-lock.json ./
RUN npm ci
COPY admin-ui/ ./
RUN npm run build

# Stage 2: Python app (existing, with admin-ui dist)
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.10.6 /uv /uvx /bin/
RUN apt-get update && apt-get install -y libpq-dev gcc g++ && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY mnemosine mnemosine/
COPY --from=admin-build /admin-ui/dist admin-ui/dist/
ENV UV_NO_DEV=1
RUN uv sync --locked
CMD ["sh", "-c", "uv run python -m mnemosine.db.init && uv run uvicorn mnemosine.api.main:app --host 0.0.0.0 --port 8000"]
```

### Step 2: Verify build

```bash
task build
```
Expected: Docker build succeeds with both stages

### Step 3: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add Dockerfile
git commit -m "feat: add multi-stage Docker build with admin UI"
```

---

## Task 13: Integration Smoke Test

**Files:**
- Create: `tests/integration/http/admin_ui.hurl` (optional, if using Hurl)

### Step 1: Manual smoke test

```bash
task dev
# Wait for stack to start
# Open http://localhost:8000/admin
# Expected: Login page loads
# Enter master key → graph selector populates
# Select a graph → GraphExplorer renders
# Run a text query → graph appears
# Run a Cypher query → graph or table appears
# Click a node → drawer opens with properties
```

### Step 2: Add Hurl smoke test (optional)

```hurl
# tests/integration/http/admin_ui.hurl
GET http://localhost:8000/admin
HTTP 200
Content-Type: text/html

GET http://localhost:8000/admin/nonexistent
HTTP 200
Content-Type: text/html
# SPA fallback returns index.html
```

### Step 3: Commit

```bash
cd /Users/msourcenik/pj/mnemosine
git add tests/integration/http/admin_ui.hurl
git commit -m "test: add admin UI smoke test"
```
