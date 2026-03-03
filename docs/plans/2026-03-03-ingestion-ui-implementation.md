# Ingestion UI & Job Monitoring — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add ingestion file upload and job monitoring to the admin UI, with React Router navigation and backend changes for multipart upload, graph info endpoint, and job listing.

**Architecture:** React Router v7 replaces conditional rendering for page navigation. New `/ingestion` route renders a job table with polling and an upload modal. Backend gains `GET /graphs/{graph_id}/info` (replaces `/schema`), `GET /graphs/{graph_id}/jobs`, and changes `POST /graphs/{graph_id}/ingest` to accept multipart form data.

**Tech Stack:** React 19, React Router v7, Ant Design 6, FastAPI, python-multipart (already a FastAPI dep)

**Design doc:** `docs/plans/2026-03-03-ingestion-ui-design.md`
**Feature spec:** `specs/features/admin-ui/ingestion-and-job-monitoring.feature`

---

### Task 1: Backend — Rename schema endpoint to info and add role

**Files:**
- Modify: `mnemosine/api/routers/schema.py` (rename to info router, add role)
- Modify: `mnemosine/api/main.py:36` (update router import)
- Modify: `mnemosine/api/deps.py` (add `resolve_role` helper)
- Modify: `mnemosine/db/schema_queries.py` (rename function)
- Modify: `tests/unit/test_schema_router.py` (update test for new endpoint)

**Step 1: Write the failing test**

Update `tests/unit/test_schema_router.py` — rename it to `tests/unit/test_info_router.py` and change endpoint from `/schema` to `/info`, assert `role` field is present in response:

```python
from __future__ import annotations

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from mnemosine.api.main import app

client = TestClient(app)

GRAPH_ID = "00000000-0000-0000-0000-000000000001"
HEADERS = {"x-api-key": "test-key"}


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.deps.resolve_role", new_callable=AsyncMock, return_value="writer")
@patch("mnemosine.api.routers.info.get_graph_schema", new_callable=AsyncMock)
def test_info_returns_schema_and_role(
    mock_schema: AsyncMock,
    mock_role: AsyncMock,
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
    resp = client.get(f"/graphs/{GRAPH_ID}/info", headers=HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data["role"] == "writer"
    assert data["entity_classes"] == ["Person", "Organization"]
    assert data["relation_types"] == ["WORKS_AT"]
    assert "Person" in data["properties"]


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.deps.resolve_role", new_callable=AsyncMock, return_value="master")
@patch("mnemosine.api.routers.info.get_graph_schema", new_callable=AsyncMock)
def test_info_master_key_returns_master_role(
    mock_schema: AsyncMock,
    mock_role: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_schema.return_value = {
        "entity_classes": [],
        "relation_types": [],
        "properties": {},
    }
    resp = client.get(f"/graphs/{GRAPH_ID}/info", headers={"x-master-key": "test"})
    assert resp.status_code == 200
    assert resp.json()["role"] == "master"
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_info_router.py -v`
Expected: FAIL (module `mnemosine.api.routers.info` not found)

**Step 3: Implement**

3a. Add `resolve_role` to `mnemosine/api/deps.py`:

```python
async def resolve_role(
    request: Request,
    x_master_key: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
) -> str:
    """Resolve the effective role of the caller on the graph in the URL path.

    Returns:
        Role string: 'reader', 'writer', 'admin', or 'master'.
    """
    if x_master_key is not None:
        if x_master_key == settings.master_key:
            return "master"
    if x_api_key is None:
        return "reader"
    graph_id = request.path_params.get("graph_id")
    if not graph_id:
        return "reader"
    rows = await fetch_all(
        "SELECT role FROM mnemosine_mgmt.role_bindings WHERE api_key = $1 AND graph_id = $2",
        x_api_key,
        graph_id,
    )
    if not rows:
        return "reader"
    # Return highest role
    for role in ("admin", "writer", "reader"):
        if any(str(r["role"]) == role for r in rows):
            return role
    return "reader"
```

3b. Rename `mnemosine/api/routers/schema.py` to `mnemosine/api/routers/info.py`. Update it:

```python
from __future__ import annotations

from fastapi import APIRouter, Depends

from mnemosine.api.deps import require_permission, resolve_role
from mnemosine.db.schema_queries import get_graph_schema

router = APIRouter(prefix="/graphs", tags=["info"])


@router.get(
    "/{graph_id}/info",
    dependencies=[Depends(require_permission("read"))],
)
async def graph_info(graph_id: str, role: str = Depends(resolve_role)) -> dict:
    """Return graph schema and caller's role.

    Args:
        graph_id: UUID of the knowledge graph.
        role: Resolved role of the caller.

    Returns:
        Dict with role, entity_classes, relation_types and properties.
    """
    schema = await get_graph_schema(graph_id)
    return {"role": role, **schema}
```

3c. Update `mnemosine/api/main.py` — change `from mnemosine.api.routers import ... schema` to `... info` and `app.include_router(schema.router)` to `app.include_router(info.router)`.

3d. Delete old `tests/unit/test_schema_router.py`.

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_info_router.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add mnemosine/api/routers/info.py mnemosine/api/deps.py mnemosine/api/main.py tests/unit/test_info_router.py
git rm mnemosine/api/routers/schema.py tests/unit/test_schema_router.py
git commit -m "refactor: rename /schema endpoint to /info and add role field"
```

---

### Task 2: Backend — Add `GET /graphs/{graph_id}/jobs` endpoint

**Files:**
- Modify: `mnemosine/api/routers/ingest.py` (add list jobs endpoint)
- Create: `tests/unit/test_ingest_router.py`

**Step 1: Write the failing test**

Create `tests/unit/test_ingest_router.py`:

```python
from __future__ import annotations

import datetime
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from mnemosine.api.main import app

client = TestClient(app)

GRAPH_ID = "00000000-0000-0000-0000-000000000001"
HEADERS = {"x-api-key": "test-key"}


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.ingest.fetch_all", new_callable=AsyncMock)
def test_list_jobs_returns_jobs_for_graph(
    mock_fetch: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_fetch.return_value = [
        {
            "id": "job-1",
            "graph_id": GRAPH_ID,
            "status": "completed",
            "created_at": datetime.datetime(2026, 3, 3, 12, 0, 0),
            "completed_at": datetime.datetime(2026, 3, 3, 12, 1, 0),
            "result": {"entities_created": 5, "relations_created": 3},
            "error": None,
            "file_name": "notes.txt",
        },
    ]
    resp = client.get(f"/graphs/{GRAPH_ID}/jobs", headers=HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["id"] == "job-1"
    assert data[0]["status"] == "completed"
    assert data[0]["file_name"] == "notes.txt"


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.ingest.fetch_all", new_callable=AsyncMock)
def test_list_jobs_returns_empty_list(
    mock_fetch: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_fetch.return_value = []
    resp = client.get(f"/graphs/{GRAPH_ID}/jobs", headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json() == []
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_ingest_router.py::test_list_jobs_returns_jobs_for_graph -v`
Expected: FAIL (404, no route)

**Step 3: Implement**

Add to `mnemosine/api/routers/ingest.py`, import `fetch_all` from `mnemosine.db.postgres`, and add the endpoint:

```python
@router.get(
    "/graphs/{graph_id}/jobs",
    dependencies=[Depends(require_permission("write"))],
)
async def list_jobs(graph_id: str) -> list[dict[str, object]]:
    """List all ingestion jobs for a graph, most recent first.

    Args:
        graph_id: UUID of the knowledge graph.

    Returns:
        List of job records.
    """
    rows = await fetch_all(
        """SELECT id, graph_id, status, created_at, completed_at, result, error, file_name
           FROM mnemosine_mgmt.ingestion_jobs
           WHERE graph_id = $1
           ORDER BY created_at DESC""",
        graph_id,
    )
    return [dict(r) for r in rows]
```

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_ingest_router.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add mnemosine/api/routers/ingest.py tests/unit/test_ingest_router.py
git commit -m "feat: add GET /graphs/{graph_id}/jobs endpoint"
```

---

### Task 3: Backend — Change ingest endpoint to multipart + add file_name column

**Files:**
- Modify: `mnemosine/api/routers/ingest.py` (multipart upload)
- Create: `mnemosine/db/migrations/003_add_file_name.sql`
- Modify: `tests/unit/test_ingest_router.py` (add multipart tests)

**Step 1: Write the failing test**

Add to `tests/unit/test_ingest_router.py`:

```python
@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
@patch("mnemosine.api.routers.ingest.ingest_task")
@patch("mnemosine.api.routers.ingest.execute", new_callable=AsyncMock)
@patch("mnemosine.api.routers.ingest.fetch_one", new_callable=AsyncMock)
def test_ingest_multipart_creates_job(
    mock_fetch: AsyncMock,
    mock_exec: AsyncMock,
    mock_task: AsyncMock,
    mock_perm: AsyncMock,
) -> None:
    mock_fetch.return_value = {"llm_config": {"extraction": {}, "embedding": {}}}
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        files={"file": ("notes.txt", b"Hello world", "text/plain")},
        headers=HEADERS,
    )
    assert resp.status_code == 202
    data = resp.json()
    assert "job_id" in data
    mock_task.delay.assert_called_once()


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
def test_ingest_rejects_unsupported_extension(
    mock_perm: AsyncMock,
) -> None:
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        files={"file": ("photo.png", b"fake image data", "image/png")},
        headers=HEADERS,
    )
    assert resp.status_code == 422


@patch("mnemosine.api.deps.check_permission", new_callable=AsyncMock)
def test_ingest_rejects_empty_file(
    mock_perm: AsyncMock,
) -> None:
    resp = client.post(
        f"/graphs/{GRAPH_ID}/ingest",
        files={"file": ("empty.txt", b"", "text/plain")},
        headers=HEADERS,
    )
    assert resp.status_code == 422
```

**Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_ingest_router.py::test_ingest_multipart_creates_job -v`
Expected: FAIL (current endpoint expects JSON body, not multipart)

**Step 3: Implement**

3a. Create migration `mnemosine/db/migrations/003_add_file_name.sql`:

```sql
ALTER TABLE mnemosine_mgmt.ingestion_jobs
    ADD COLUMN IF NOT EXISTS file_name TEXT;
```

3b. Rewrite the `ingest` endpoint in `mnemosine/api/routers/ingest.py`:

```python
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile

ALLOWED_EXTENSIONS = {".txt", ".md"}


@router.post(
    "/graphs/{graph_id}/ingest",
    status_code=202,
    dependencies=[Depends(require_permission("write"))],
)
async def ingest(
    graph_id: str,
    file: UploadFile = File(...),
    metadata: str = Form("{}"),
) -> dict[str, str]:
    """Start an asynchronous ingestion job from an uploaded file. Requires write permission.

    Args:
        graph_id: UUID of the knowledge graph.
        file: Uploaded text file (.txt or .md).
        metadata: Optional JSON string with metadata.

    Returns:
        Dict with job_id.

    Raises:
        HTTPException: 422 if file type unsupported or file empty, 404 if graph not found.
    """
    # Validate extension
    import os
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    # Read and validate content
    content = await file.read()
    if len(content) == 0:
        raise HTTPException(status_code=422, detail="File is empty")

    text = content.decode("utf-8")

    graph_row = await fetch_one(
        "SELECT llm_config FROM mnemosine_mgmt.graphs WHERE id=$1", graph_id
    )
    if graph_row is None:
        raise HTTPException(status_code=404, detail="Graph not found")

    meta = json.loads(metadata)

    job_id = str(uuid.uuid4())
    await execute(
        "INSERT INTO mnemosine_mgmt.ingestion_jobs (id, graph_id, file_name) VALUES ($1, $2, $3)",
        job_id,
        graph_id,
        file.filename,
    )
    llm_config = graph_row["llm_config"]
    if isinstance(llm_config, str):
        llm_config = json.loads(llm_config)
    ingest_task.delay(graph_id, text, dict(llm_config), job_id)
    return {"job_id": job_id}
```

Remove the old `IngestRequest` class.

**Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_ingest_router.py -v`
Expected: PASS

**Step 5: Run all tests to ensure nothing is broken**

Run: `uv run pytest tests/unit/ -v`
Expected: PASS (the old JSON-based ingest test in `test_api_routers.py` may need updating — it sends JSON but the endpoint now expects multipart. Update it to send multipart or remove it.)

**Step 6: Commit**

```bash
git add mnemosine/api/routers/ingest.py mnemosine/db/migrations/003_add_file_name.sql tests/unit/test_ingest_router.py tests/unit/test_api_routers.py
git commit -m "feat: change ingest endpoint to multipart upload with file validation"
```

---

### Task 4: Frontend — Add React Router and navigation

**Files:**
- Modify: `admin-ui/src/App.tsx`
- Modify: `admin-ui/src/components/layout/AppLayout.tsx`
- Modify: `admin-ui/src/api/client.ts` (change `getSchema` → `getGraphInfo`)
- Modify: `admin-ui/src/api/types.ts` (update `GraphSchema` → `GraphInfo`)
- Modify: `admin-ui/src/pages/GraphExplorer.tsx` (update schema call)
- Modify: `admin-ui/vite.config.ts` (add proxy for `/jobs`)

**Step 1: Update types**

In `admin-ui/src/api/types.ts`, replace `GraphSchema` with:

```typescript
export interface GraphInfo {
  role: "reader" | "writer" | "admin" | "master";
  entity_classes: string[];
  relation_types: string[];
  properties: Record<string, string[]>;
}

export interface IngestionJob {
  id: string;
  graph_id: string;
  status: "pending" | "running" | "completed" | "failed";
  created_at: string;
  completed_at: string | null;
  result: { entities_created?: number; relations_created?: number } | null;
  error: string | null;
  file_name: string | null;
}
```

**Step 2: Update ApiClient**

In `admin-ui/src/api/client.ts`, replace `getSchema` with `getGraphInfo` and add new methods. Also add a `requestRaw` method for multipart (no Content-Type header):

```typescript
getGraphInfo(graphId: string): Promise<GraphInfo> {
  return this.request(`/graphs/${graphId}/info`);
}

listJobs(graphId: string): Promise<IngestionJob[]> {
  return this.request(`/graphs/${graphId}/jobs`);
}

async ingest(graphId: string, file: File, metadata?: Record<string, unknown>): Promise<{ job_id: string }> {
  const formData = new FormData();
  formData.append("file", file);
  if (metadata) {
    formData.append("metadata", JSON.stringify(metadata));
  }
  const authHeader: Record<string, string> =
    this.authType === "master_key"
      ? { "X-Master-Key": this.key }
      : { "X-API-Key": this.key };

  const resp = await fetch(`/graphs/${graphId}/ingest`, {
    method: "POST",
    headers: authHeader,  // no Content-Type — browser sets multipart boundary
    body: formData,
  });
  if (!resp.ok) {
    const body = await resp.text();
    throw new Error(`${resp.status}: ${body}`);
  }
  return resp.json();
}
```

**Step 3: Update GraphExplorer to use getGraphInfo**

In `admin-ui/src/pages/GraphExplorer.tsx`:
- Change `GraphSchema` import to `GraphInfo`
- Change `schema` state type from `GraphSchema | null` to `GraphInfo | null`
- Change `client?.getSchema(graphId)` to `client?.getGraphInfo(graphId)`

**Step 4: Add React Router to App.tsx**

Replace `admin-ui/src/App.tsx`:

```tsx
import { useState, useEffect } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { ConfigProvider } from "antd";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import LoginPage from "./pages/LoginPage";
import AppLayout from "./components/layout/AppLayout";
import GraphExplorer from "./pages/GraphExplorer";
import IngestionPage from "./pages/IngestionPage";
import type { GraphInfo } from "./api/types";

const ACCENT_COLOR = "#0d5e5e";

function AppContent() {
  const { apiKey, client, login } = useAuth();
  const [selectedGraph, setSelectedGraph] = useState<string | null>(null);
  const [graphInfo, setGraphInfo] = useState<GraphInfo | null>(null);

  useEffect(() => {
    if (!client || !selectedGraph) {
      setGraphInfo(null);
      return;
    }
    client.getGraphInfo(selectedGraph).then(setGraphInfo).catch(() => setGraphInfo(null));
  }, [client, selectedGraph]);

  if (!apiKey) {
    return <LoginPage onLogin={login} />;
  }

  const canWrite = graphInfo != null && ["writer", "admin", "master"].includes(graphInfo.role);

  return (
    <AppLayout
      selectedGraph={selectedGraph}
      onGraphChange={setSelectedGraph}
      canWrite={canWrite}
    >
      {selectedGraph ? (
        <Routes>
          <Route path="/retrieval" element={<GraphExplorer graphId={selectedGraph} graphInfo={graphInfo} />} />
          {canWrite && (
            <Route path="/ingestion" element={<IngestionPage graphId={selectedGraph} />} />
          )}
          <Route path="*" element={<Navigate to="/retrieval" replace />} />
        </Routes>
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
    <BrowserRouter basename="/admin">
      <ConfigProvider theme={{ token: { colorPrimary: ACCENT_COLOR } }}>
        <AuthProvider>
          <AppContent />
        </AuthProvider>
      </ConfigProvider>
    </BrowserRouter>
  );
}
```

**Step 5: Update AppLayout with navigation**

In `admin-ui/src/components/layout/AppLayout.tsx`, add a `Segmented` control for navigation:

```tsx
import { Layout, Select, Button, Segmented } from "antd";
import { LogoutOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import type { GraphSummary } from "../../api/types";

const { Header, Content } = Layout;

interface Props {
  children: React.ReactNode;
  selectedGraph: string | null;
  onGraphChange: (graphId: string) => void;
  canWrite: boolean;
}

export default function AppLayout({ children, selectedGraph, onGraphChange, canWrite }: Props) {
  const { client, logout } = useAuth();
  const [graphs, setGraphs] = useState<GraphSummary[]>([]);
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    client?.listGraphs().then(setGraphs).catch(console.error);
  }, [client]);

  const currentPage = location.pathname.startsWith("/ingestion") ? "ingestion" : "retrieval";

  const navOptions = canWrite
    ? [
        { label: "Retrieval", value: "retrieval" },
        { label: "Ingestion", value: "ingestion" },
      ]
    : [{ label: "Retrieval", value: "retrieval" }];

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Header style={{ display: "flex", alignItems: "center", gap: 16, padding: "0 24px", background: "#f0f0f0", borderBottom: "1px solid #e0e0e0" }}>
        <img src="/admin/logo-only.png" alt="Mnemosine" style={{ height: 32 }} />
        <Select
          placeholder="Select graph"
          value={selectedGraph ?? undefined}
          onChange={onGraphChange}
          style={{ width: 300 }}
          options={graphs.map((g) => ({ label: g.name, value: g.id }))}
        />
        {selectedGraph && (
          <Segmented
            options={navOptions}
            value={currentPage}
            onChange={(val) => navigate(`/${val}`)}
          />
        )}
        <div style={{ flex: 1 }} />
        <Button icon={<LogoutOutlined />} type="text" style={{ color: "#555" }} onClick={logout}>
          Logout
        </Button>
      </Header>
      <Content style={{ padding: 0 }}>{children}</Content>
    </Layout>
  );
}
```

**Step 6: Update vite proxy config**

In `admin-ui/vite.config.ts`, add `/jobs` proxy:

```typescript
server: {
  proxy: {
    "/graphs": "http://localhost:8000",
    "/jobs": "http://localhost:8000",
    "/health": "http://localhost:8000",
    "/api-keys": "http://localhost:8000",
    "/role-bindings": "http://localhost:8000",
  },
},
```

**Step 7: Update GraphExplorer to accept graphInfo prop**

Change `GraphExplorer` props to accept `graphInfo` instead of fetching schema internally:

```typescript
interface Props {
  graphId: string;
  graphInfo: GraphInfo | null;
}

export default function GraphExplorer({ graphId, graphInfo }: Props) {
  // Remove the local schema state and useEffect that fetches it
  // Use graphInfo directly instead of schema throughout the component
  // (graphInfo has the same entity_classes, relation_types, properties fields)
```

Replace all `schema` references with `graphInfo` in the JSX.

**Step 8: Create placeholder IngestionPage**

Create `admin-ui/src/pages/IngestionPage.tsx` with minimal content (will be fleshed out in Task 5):

```tsx
interface Props {
  graphId: string;
}

export default function IngestionPage({ graphId: _graphId }: Props) {
  return <div style={{ padding: 24 }}>Ingestion page — coming soon</div>;
}
```

**Step 9: Verify manually**

Run: `cd admin-ui && npm run build` (ensure no TS errors)
Expected: Build succeeds

**Step 10: Commit**

```bash
git add admin-ui/src/
git commit -m "feat(admin-ui): add React Router navigation with retrieval/ingestion pages"
```

---

### Task 5: Frontend — IngestionPage with job table and polling

**Files:**
- Modify: `admin-ui/src/pages/IngestionPage.tsx`

**Step 1: Implement the full IngestionPage**

```tsx
import { useState, useEffect, useCallback, useRef } from "react";
import { Table, Tag, Button, Alert, Typography } from "antd";
import { PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import { useAuth } from "../hooks/useAuth";
import type { IngestionJob } from "../api/types";
import UploadModal from "../components/ingestion/UploadModal";

const POLL_INTERVAL_MS = 5000;

const STATUS_COLORS: Record<string, string> = {
  pending: "default",
  running: "processing",
  completed: "success",
  failed: "error",
};

interface Props {
  graphId: string;
}

export default function IngestionPage({ graphId }: Props) {
  const { client } = useAuth();
  const [jobs, setJobs] = useState<IngestionJob[]>([]);
  const [loading, setLoading] = useState(false);
  const [pollError, setPollError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const fetchJobs = useCallback(async () => {
    if (!client) return;
    try {
      const data = await client.listJobs(graphId);
      setJobs(data);
      setPollError(null);
    } catch (err) {
      setPollError(String(err));
    }
  }, [client, graphId]);

  // Initial load
  useEffect(() => {
    setLoading(true);
    fetchJobs().finally(() => setLoading(false));
  }, [fetchJobs]);

  // Polling
  useEffect(() => {
    intervalRef.current = setInterval(fetchJobs, POLL_INTERVAL_MS);
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [fetchJobs]);

  const handleRetry = useCallback(
    async (job: IngestionJob) => {
      if (!client || !job.file_name) return;
      // For retry we need to re-fetch the file — but we don't store content.
      // The retry re-submits with the same file_name as metadata marker.
      // NOTE: Retry requires the original file content, which the backend doesn't store.
      // For now, show a message that retry needs re-upload.
      // This is a known limitation documented in the design.
      setModalOpen(true);
    },
    [client],
  );

  const columns = [
    {
      title: "File",
      dataIndex: "file_name",
      key: "file_name",
      render: (v: string | null) => v ?? "—",
    },
    {
      title: "Status",
      dataIndex: "status",
      key: "status",
      render: (status: string) => (
        <Tag color={STATUS_COLORS[status] ?? "default"}>{status}</Tag>
      ),
    },
    {
      title: "Created",
      dataIndex: "created_at",
      key: "created_at",
      render: (v: string) => new Date(v).toLocaleString(),
    },
    {
      title: "Completed",
      dataIndex: "completed_at",
      key: "completed_at",
      render: (v: string | null) => (v ? new Date(v).toLocaleString() : "—"),
    },
    {
      title: "Result",
      dataIndex: "result",
      key: "result",
      render: (r: IngestionJob["result"]) =>
        r ? `${r.entities_created ?? 0} entities, ${r.relations_created ?? 0} relations` : "—",
    },
    {
      title: "Actions",
      key: "actions",
      render: (_: unknown, record: IngestionJob) =>
        record.status === "failed" ? (
          <Button size="small" icon={<ReloadOutlined />} onClick={() => handleRetry(record)}>
            Retry
          </Button>
        ) : null,
    },
  ];

  return (
    <div style={{ maxWidth: 1200, margin: "0 auto", padding: 24 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <Typography.Title level={4} style={{ margin: 0 }}>
          Ingestion Jobs
        </Typography.Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
          Add file
        </Button>
      </div>

      {pollError && (
        <Alert
          message="Failed to refresh job list"
          description={pollError}
          type="error"
          showIcon
          closable
          style={{ marginBottom: 16 }}
        />
      )}

      <Table
        dataSource={jobs}
        columns={columns}
        rowKey="id"
        loading={loading}
        pagination={{ pageSize: 20 }}
      />

      <UploadModal
        open={modalOpen}
        graphId={graphId}
        onClose={() => setModalOpen(false)}
        onSuccess={fetchJobs}
      />
    </div>
  );
}
```

**Step 2: Verify build**

Run: `cd admin-ui && npm run build`
Expected: FAIL (UploadModal doesn't exist yet — that's expected, Task 6 creates it)

**Step 3: Commit**

```bash
git add admin-ui/src/pages/IngestionPage.tsx
git commit -m "feat(admin-ui): implement IngestionPage with job table and polling"
```

---

### Task 6: Frontend — UploadModal component

**Files:**
- Create: `admin-ui/src/components/ingestion/UploadModal.tsx`

**Step 1: Implement UploadModal**

```tsx
import { useState } from "react";
import { Modal, Upload, Button, Alert, message } from "antd";
import { InboxOutlined } from "@ant-design/icons";
import type { UploadFile } from "antd";
import { useAuth } from "../../hooks/useAuth";

const ALLOWED_EXTENSIONS = [".txt", ".md"];

interface Props {
  open: boolean;
  graphId: string;
  onClose: () => void;
  onSuccess: () => void;
}

export default function UploadModal({ open, graphId, onClose, onSuccess }: Props) {
  const { client } = useAuth();
  const [fileList, setFileList] = useState<UploadFile[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);

  const validateFile = (file: File): string | null => {
    const ext = file.name.substring(file.name.lastIndexOf(".")).toLowerCase();
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      return `"${file.name}" — unsupported file type. Only .txt and .md are allowed.`;
    }
    if (file.size === 0) {
      return `"${file.name}" — file is empty.`;
    }
    return null;
  };

  const handleBeforeUpload = (file: File) => {
    const error = validateFile(file);
    if (error) {
      setErrors((prev) => [...prev, error]);
      return Upload.LIST_IGNORE;
    }
    return false; // prevent auto upload
  };

  const handleSubmit = async () => {
    if (!client || fileList.length === 0) return;
    setSubmitting(true);
    setErrors([]);
    const newErrors: string[] = [];
    let successCount = 0;

    for (const item of fileList) {
      const file = item.originFileObj;
      if (!file) continue;
      try {
        await client.ingest(graphId, file);
        successCount++;
      } catch (err) {
        newErrors.push(`"${file.name}" — ${String(err)}`);
      }
    }

    setSubmitting(false);

    if (successCount > 0) {
      message.success(`${successCount} file(s) submitted for ingestion`);
      onSuccess();
    }

    if (newErrors.length > 0) {
      setErrors(newErrors);
    } else {
      handleClose();
    }
  };

  const handleClose = () => {
    setFileList([]);
    setErrors([]);
    onClose();
  };

  return (
    <Modal
      title="Upload files for ingestion"
      open={open}
      onCancel={handleClose}
      footer={[
        <Button key="cancel" onClick={handleClose}>
          Cancel
        </Button>,
        <Button
          key="submit"
          type="primary"
          loading={submitting}
          disabled={fileList.length === 0}
          onClick={handleSubmit}
        >
          Submit
        </Button>,
      ]}
    >
      <Upload.Dragger
        multiple
        fileList={fileList}
        onChange={({ fileList: fl }) => setFileList(fl)}
        beforeUpload={handleBeforeUpload}
        accept=".txt,.md"
      >
        <p className="ant-upload-drag-icon">
          <InboxOutlined />
        </p>
        <p className="ant-upload-text">Click or drag files to this area</p>
        <p className="ant-upload-hint">Supports .txt and .md files</p>
      </Upload.Dragger>

      {errors.length > 0 && (
        <Alert
          type="error"
          message="Some files could not be processed"
          description={
            <ul style={{ margin: 0, paddingLeft: 16 }}>
              {errors.map((e, i) => (
                <li key={i}>{e}</li>
              ))}
            </ul>
          }
          style={{ marginTop: 16 }}
          closable
          onClose={() => setErrors([])}
        />
      )}
    </Modal>
  );
}
```

**Step 2: Verify full build**

Run: `cd admin-ui && npm run build`
Expected: Build succeeds with no TS errors

**Step 3: Commit**

```bash
git add admin-ui/src/components/ingestion/UploadModal.tsx
git commit -m "feat(admin-ui): add UploadModal with drag-and-drop file validation"
```

---

### Task 7: Fix existing tests and run full suite

**Files:**
- Modify: `tests/unit/test_api_routers.py` (update ingest test to multipart)
- Modify: `admin-ui/src/__tests__/LoginPage.test.tsx` (if React Router breaks it)

**Step 1: Update test_api_routers.py**

Change `test_ingest_without_api_key_returns_422_or_401` to use multipart:

```python
def test_ingest_without_api_key_returns_422_or_401() -> None:
    from mnemosine.api.main import app

    client = TestClient(app)
    response = client.post(
        "/graphs/test-uuid/ingest",
        files={"file": ("test.txt", b"hello", "text/plain")},
    )
    assert response.status_code in (401, 422)
```

**Step 2: Run all backend tests**

Run: `uv run pytest tests/unit/ -v`
Expected: ALL PASS

**Step 3: Run frontend build**

Run: `cd admin-ui && npm run build`
Expected: Build succeeds

**Step 4: Run lint**

Run: `task lint`
Expected: No errors (fix any ruff/mypy issues if found)

**Step 5: Commit**

```bash
git add tests/unit/test_api_routers.py
git commit -m "fix: update existing tests for multipart ingest endpoint"
```

---

## Summary

| Task | Description | Backend | Frontend |
|------|-------------|---------|----------|
| 1 | Rename `/schema` → `/info` + add role | X | |
| 2 | Add `GET /graphs/{graph_id}/jobs` | X | |
| 3 | Change ingest to multipart + file_name column | X | |
| 4 | React Router + navigation + types | | X |
| 5 | IngestionPage with job table + polling | | X |
| 6 | UploadModal with drag-and-drop + validation | | X |
| 7 | Fix existing tests, full suite validation | X | X |

Tasks 1-3 are backend (independent of each other, can be parallelized).
Tasks 4-6 are frontend (sequential: 4 → 5 → 6).
Task 7 is final validation.
