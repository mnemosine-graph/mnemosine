# Admin UI Dashboard Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a stats endpoint (`GET /graphs/{id}/stats`) and a Dashboard UI (per-graph + global overview) showing entity counts by class, relation count, and recent job history.

**Architecture:** New backend router reads from `node_embeddings` (entity counts), AGE (relation count), and `ingestion_jobs` (job history). New React pages render stats cards + class bar chart + job table. Route `/overview` replaces `/retrieval` as the default landing page.

**Tech Stack:** Python 3.12 + FastAPI + asyncpg + psycopg2/AGE · React 19 + TypeScript + Ant Design · pytest + `unittest.mock`

---

## Chunk 1: Backend

### Task 1: Pydantic models

**Files:**
- Create: `mnemosine/models/stats.py`
- Test: `tests/unit/test_stats.py` (new file)

- [ ] **Step 1: Create `tests/unit/test_stats.py`** with import smoke test:

```python
from __future__ import annotations

from mnemosine.models.stats import EntityClassCount, GraphStats, RecentJob


def test_entity_class_count_model() -> None:
    m = EntityClassCount(class_name="Person", count=42)
    assert m.class_name == "Person"
    assert m.count == 42


def test_recent_job_model_with_nulls() -> None:
    m = RecentJob(
        id="job-1",
        file_name=None,
        status="pending",
        created_at="2026-03-17T10:00:00",
        completed_at=None,
        entities_created=None,
        relations_created=None,
    )
    assert m.status == "pending"
    assert m.completed_at is None


def test_graph_stats_model() -> None:
    stats = GraphStats(
        entity_count=10,
        entity_classes=[EntityClassCount(class_name="Person", count=10)],
        relation_count=5,
        job_count=3,
        recent_jobs=[],
    )
    assert stats.entity_count == 10
    assert len(stats.entity_classes) == 1
```

- [ ] **Step 2: Run to verify it fails**

```bash
uv run pytest tests/unit/test_stats.py -v
```
Expected: FAIL — `ModuleNotFoundError: mnemosine.models.stats`

- [ ] **Step 3: Create `mnemosine/models/stats.py`**

```python
from __future__ import annotations

from pydantic import BaseModel


class EntityClassCount(BaseModel):
    """Entity count for a single ontology class."""

    class_name: str
    count: int


class RecentJob(BaseModel):
    """Summary of a single ingestion job for the dashboard."""

    id: str
    file_name: str | None
    status: str
    created_at: str
    completed_at: str | None
    entities_created: int | None
    relations_created: int | None


class GraphStats(BaseModel):
    """Aggregate statistics for a knowledge graph.

    entity_classes is ordered by count DESC.
    recent_jobs contains the latest 10 jobs regardless of status.
    job_count counts only completed jobs.
    """

    entity_count: int
    entity_classes: list[EntityClassCount]
    relation_count: int
    job_count: int
    recent_jobs: list[RecentJob]
```

- [ ] **Step 4: Run to verify it passes**

```bash
uv run pytest tests/unit/test_stats.py -v
```
Expected: 3 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add mnemosine/models/stats.py tests/unit/test_stats.py
git commit -m "feat(stats): add GraphStats Pydantic models"
```

---

### Task 2: DB helpers

**Files:**
- Create: `mnemosine/db/stats.py`
- Test: `tests/unit/test_stats.py` (extend)

The three helpers aggregate from `node_embeddings` (asyncpg), AGE (psycopg2 via `age_execute`), and `ingestion_jobs` (asyncpg).

**Important:** `age_execute` returns raw AGE agtype values. `parse_agtype_value` (from `mnemosine.db.age`) strips the `::integer` suffix and `json.loads` the value → returns a Python `int` or `float`. Cast with `int()`.

- [ ] **Step 1: Add DB helper tests to `tests/unit/test_stats.py`**

Append these tests to the file:

```python
from unittest.mock import AsyncMock, patch
import pytest


# ---------------------------------------------------------------------------
# get_entity_class_counts
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_entity_class_counts_returns_sorted_list() -> None:
    from mnemosine.db.stats import get_entity_class_counts

    fake_rows = [
        {"entity_class": "Person", "cnt": 61},
        {"entity_class": "Company", "cnt": 38},
    ]
    with patch("mnemosine.db.stats.fetch_all", new_callable=AsyncMock, return_value=fake_rows):
        result = await get_entity_class_counts("graph-uuid")

    assert len(result) == 2
    assert result[0].class_name == "Person"
    assert result[0].count == 61
    assert result[1].class_name == "Company"


@pytest.mark.asyncio
async def test_get_entity_class_counts_empty_graph() -> None:
    from mnemosine.db.stats import get_entity_class_counts

    with patch("mnemosine.db.stats.fetch_all", new_callable=AsyncMock, return_value=[]):
        result = await get_entity_class_counts("graph-uuid")

    assert result == []


# ---------------------------------------------------------------------------
# get_relation_count
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_relation_count_returns_int() -> None:
    from mnemosine.db.stats import get_relation_count

    # AGE returns agtype scalar with type suffix: "42::integer"
    # parse_agtype_value strips "::integer" then json.loads("42") → 42
    with patch("mnemosine.db.stats.age_execute", new_callable=AsyncMock, return_value=[{"n": "42::integer"}]):
        result = await get_relation_count("graph-uuid")

    assert result == 42


@pytest.mark.asyncio
async def test_get_relation_count_empty_graph() -> None:
    from mnemosine.db.stats import get_relation_count

    with patch("mnemosine.db.stats.age_execute", new_callable=AsyncMock, return_value=[]):
        result = await get_relation_count("graph-uuid")

    assert result == 0


# ---------------------------------------------------------------------------
# get_job_stats
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_job_stats_maps_completed_count_and_recent_jobs() -> None:
    import datetime
    from mnemosine.db.stats import get_job_stats

    fake_rows = [
        {
            "id": "job-abc",
            "file_name": "report.pdf",
            "status": "completed",
            "created_at": datetime.datetime(2026, 3, 17, 10, 0, 0),
            "completed_at": datetime.datetime(2026, 3, 17, 10, 1, 0),
            "result": {"entities_created": 23, "relations_created": 15},
        },
        {
            "id": "job-def",
            "file_name": None,
            "status": "failed",
            "created_at": datetime.datetime(2026, 3, 16, 9, 0, 0),
            "completed_at": None,
            "result": None,
        },
    ]
    fake_count = {"n": 1}

    with (
        patch("mnemosine.db.stats.fetch_all", new_callable=AsyncMock, return_value=fake_rows),
        patch("mnemosine.db.stats.fetch_one", new_callable=AsyncMock, return_value=fake_count),
    ):
        job_count, recent_jobs = await get_job_stats("graph-uuid")

    assert job_count == 1
    assert len(recent_jobs) == 2
    assert recent_jobs[0].id == "job-abc"
    assert recent_jobs[0].entities_created == 23
    assert recent_jobs[0].relations_created == 15
    assert recent_jobs[1].file_name is None
    assert recent_jobs[1].entities_created is None
    assert recent_jobs[1].completed_at is None


@pytest.mark.asyncio
async def test_get_job_stats_no_jobs() -> None:
    from mnemosine.db.stats import get_job_stats

    with (
        patch("mnemosine.db.stats.fetch_all", new_callable=AsyncMock, return_value=[]),
        patch("mnemosine.db.stats.fetch_one", new_callable=AsyncMock, return_value={"n": 0}),
    ):
        job_count, recent_jobs = await get_job_stats("graph-uuid")

    assert job_count == 0
    assert recent_jobs == []
```

- [ ] **Step 2: Run to verify tests fail**

```bash
uv run pytest tests/unit/test_stats.py -v
```
Expected: FAIL — `ModuleNotFoundError: mnemosine.db.stats`

- [ ] **Step 3: Create `mnemosine/db/stats.py`**

```python
from __future__ import annotations

from mnemosine.db.age import age_execute, parse_agtype_value
from mnemosine.db.postgres import fetch_all, fetch_one
from mnemosine.models.stats import EntityClassCount, GraphStats, RecentJob


async def get_entity_class_counts(graph_id: str) -> list[EntityClassCount]:
    """Aggregate entity counts per ontology class from node_embeddings.

    Args:
        graph_id: UUID of the target graph.

    Returns:
        List of EntityClassCount ordered by count DESC. Empty list if no entities.
    """
    rows = await fetch_all(
        """SELECT entity_class, COUNT(*)::int AS cnt
           FROM mnemosine_mgmt.node_embeddings
           WHERE graph_id = $1
           GROUP BY entity_class
           ORDER BY cnt DESC""",
        graph_id,
    )
    return [EntityClassCount(class_name=str(r["entity_class"]), count=int(r["cnt"])) for r in rows]


async def get_relation_count(graph_id: str) -> int:
    """Count all relations in the AGE graph.

    Args:
        graph_id: UUID of the target graph.

    Returns:
        Total relation count. Returns 0 if the graph has no edges.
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
    # parse_agtype_value strips the AGE type suffix (e.g. "::integer") and
    # json.loads the inner value, returning a Python int or float.
    return int(parse_agtype_value(rows[0]["n"]))


async def get_job_stats(graph_id: str) -> tuple[int, list[RecentJob]]:
    """Fetch job summary for the graph.

    Args:
        graph_id: UUID of the target graph.

    Returns:
        Tuple of (completed_job_count, recent_jobs) where recent_jobs contains
        at most 10 jobs ordered by created_at DESC.
    """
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
            status=str(r["status"]),
            created_at=r["created_at"].isoformat(),
            completed_at=r["completed_at"].isoformat() if r["completed_at"] else None,
            entities_created=r["result"].get("entities_created") if r["result"] else None,
            relations_created=r["result"].get("relations_created") if r["result"] else None,
        )
        for r in rows
    ]
    return (completed_row["n"] if completed_row else 0), recent_jobs
```

- [ ] **Step 4: Run to verify all tests pass**

```bash
uv run pytest tests/unit/test_stats.py -v
```
Expected: all 10 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add mnemosine/db/stats.py tests/unit/test_stats.py
git commit -m "feat(stats): add DB aggregation helpers for graph stats"
```

---

### Task 3: Stats router + registration

**Files:**
- Create: `mnemosine/api/routers/stats.py`
- Modify: `mnemosine/api/main.py` (1 import line + 1 `include_router` call)
- Test: `tests/unit/test_stats.py` (extend with router tests)

The router uses `require_permission("read")` — the same FastAPI dependency used in all other graph-scoped endpoints. Test pattern follows `test_ingest_router.py`: patch `mnemosine.api.deps.fetch_all` to mock auth, patch the DB helpers in their module.

- [ ] **Step 1: Add router tests to `tests/unit/test_stats.py`**

Append:

```python
import os
from fastapi.testclient import TestClient

GRAPH_ID = "00000000-0000-0000-0000-000000000001"
HEADERS = {"x-api-key": "test-key"}


def _make_app():
    """Import app inside each test to avoid module caching issues."""
    from mnemosine.api.main import app
    return app


def test_graph_stats_endpoint_returns_200() -> None:
    fake_classes = [EntityClassCount(class_name="Person", count=5)]
    fake_jobs = []

    with (
        patch("mnemosine.api.deps.fetch_all", new_callable=AsyncMock,
              return_value=[{"role": "reader"}]),
        patch("mnemosine.api.routers.stats.get_entity_class_counts",
              new_callable=AsyncMock, return_value=fake_classes),
        patch("mnemosine.api.routers.stats.get_relation_count",
              new_callable=AsyncMock, return_value=3),
        patch("mnemosine.api.routers.stats.get_job_stats",
              new_callable=AsyncMock, return_value=(2, fake_jobs)),
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        client = TestClient(_make_app())
        response = client.get(f"/graphs/{GRAPH_ID}/stats", headers=HEADERS)

    assert response.status_code == 200
    data = response.json()
    assert data["entity_count"] == 5
    assert data["relation_count"] == 3
    assert data["job_count"] == 2
    assert data["entity_classes"][0]["class_name"] == "Person"
    assert data["recent_jobs"] == []


def test_graph_stats_endpoint_403_no_access() -> None:
    with (
        patch("mnemosine.api.deps.fetch_all", new_callable=AsyncMock, return_value=[]),
        patch.dict(os.environ, {"MASTER_KEY": "secret"}),
    ):
        client = TestClient(_make_app())
        response = client.get(f"/graphs/{GRAPH_ID}/stats", headers=HEADERS)

    assert response.status_code == 403


def test_graph_stats_endpoint_master_key_bypasses_auth() -> None:
    fake_classes = [EntityClassCount(class_name="Company", count=10)]

    with (
        patch("mnemosine.api.routers.stats.get_entity_class_counts",
              new_callable=AsyncMock, return_value=fake_classes),
        patch("mnemosine.api.routers.stats.get_relation_count",
              new_callable=AsyncMock, return_value=0),
        patch("mnemosine.api.routers.stats.get_job_stats",
              new_callable=AsyncMock, return_value=(0, [])),
        patch.dict(os.environ, {"MASTER_KEY": "master-secret"}),
    ):
        client = TestClient(_make_app())
        response = client.get(
            f"/graphs/{GRAPH_ID}/stats",
            headers={"x-master-key": "master-secret"},
        )

    assert response.status_code == 200
    assert response.json()["entity_count"] == 10
```

- [ ] **Step 2: Run to verify tests fail**

```bash
uv run pytest tests/unit/test_stats.py::test_graph_stats_endpoint_returns_200 -v
```
Expected: FAIL — router not registered yet.

- [ ] **Step 3: Create `mnemosine/api/routers/stats.py`**

```python
from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends

from mnemosine.api.deps import require_permission
from mnemosine.db.stats import get_entity_class_counts, get_job_stats, get_relation_count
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
        GraphStats con entity count per classe, relation count, job count e job recenti.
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

- [ ] **Step 4: Register router in `mnemosine/api/main.py`**

In the import line (line 12), add `stats` to the existing import:
```python
from mnemosine.api.routers import api_keys, graphs, info, ingest, ontology, query, role_bindings, stats
```

After the last `app.include_router(...)` call (after `app.include_router(info.router)`), add:
```python
app.include_router(stats.router)
```

- [ ] **Step 5: Run all stats tests**

```bash
uv run pytest tests/unit/test_stats.py -v
```
Expected: all 13 tests PASS.

- [ ] **Step 6: Run full lint + type check**

```bash
uv run task lint
```
Expected: no errors.

- [ ] **Step 7: Commit**

```bash
git add mnemosine/api/routers/stats.py mnemosine/api/main.py tests/unit/test_stats.py
git commit -m "feat(stats): add GET /graphs/{id}/stats endpoint"
```

---

## Chunk 2: Frontend

### Task 4: API types + client method

**Files:**
- Modify: `admin-ui/src/api/types.ts`
- Modify: `admin-ui/src/api/client.ts`

No test file — verify with TypeScript build at end of chunk.

- [ ] **Step 1: Add interfaces to `admin-ui/src/api/types.ts`**

Append at the end of the file:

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

- [ ] **Step 2: Add `getGraphStats` to `admin-ui/src/api/client.ts`**

Add the import at the top of client.ts (or update the existing types import):
```typescript
import type { ..., GraphStats } from "./types";
```

Add the method to the `ApiClient` class, after `listJobs`:
```typescript
getGraphStats(graphId: string): Promise<GraphStats> {
  return this.request<GraphStats>(`/graphs/${graphId}/stats`);
}
```

- [ ] **Step 3: Run TypeScript build to verify no errors**

```bash
cd admin-ui && npm run build
```
Expected: build succeeds, no type errors.

- [ ] **Step 4: Commit**

```bash
git add admin-ui/src/api/types.ts admin-ui/src/api/client.ts
git commit -m "feat(dashboard): add GraphStats types and getGraphStats client method"
```

---

### Task 5: DashboardPage

**Files:**
- Create: `admin-ui/src/pages/DashboardPage.tsx`

Shows entity counts, relation count, job count (stat cards), entity class bar chart, and recent jobs table for the selected graph.

- [ ] **Step 1: Create `admin-ui/src/pages/DashboardPage.tsx`**

```tsx
import { useEffect, useState } from "react";
import { Alert, Spin } from "antd";
import { useAuth } from "../hooks/useAuth";
import type { GraphStats } from "../api/types";

interface Props {
  graphId: string;
}

export default function DashboardPage({ graphId }: Props) {
  const { client } = useAuth();
  const [stats, setStats] = useState<GraphStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!client) return;
    setLoading(true);
    setError(null);
    client
      .getGraphStats(graphId)
      .then(setStats)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Errore nel caricamento delle statistiche"))
      .finally(() => setLoading(false));
  }, [client, graphId]);

  if (loading) {
    return (
      <div style={{ display: "flex", justifyContent: "center", paddingTop: 80 }}>
        <Spin size="large" />
      </div>
    );
  }

  if (error) {
    return (
      <div style={{ padding: 24 }}>
        <Alert type="error" message={error} />
      </div>
    );
  }

  if (!stats) return null;

  const maxCount = stats.entity_classes[0]?.count ?? 1;

  return (
    <div style={{ padding: 24, background: "#f8f9fa", minHeight: "100%" }}>
      {/* Stat cards */}
      <div style={{ display: "flex", gap: 16, marginBottom: 24 }}>
        <StatCard label="Entità totali" value={stats.entity_count} />
        <StatCard label="Relazioni totali" value={stats.relation_count} />
        <StatCard label="Job completati" value={stats.job_count} />
      </div>

      <div style={{ display: "flex", gap: 16 }}>
        {/* Entity class breakdown */}
        <div style={{ flex: 1, background: "white", borderRadius: 8, padding: 20, border: "1px solid #e8e8e8" }}>
          <SectionLabel>Entità per classe</SectionLabel>
          {stats.entity_classes.length === 0 ? (
            <p style={{ color: "#999", fontSize: 13 }}>Nessuna entità ancora ingerita</p>
          ) : (
            stats.entity_classes.map((c) => (
              <div key={c.class_name} style={{ display: "flex", alignItems: "center", gap: 10, padding: "6px 0", borderBottom: "1px solid #f5f5f5" }}>
                <span style={{ width: 90, fontSize: 13, color: "#555", flexShrink: 0 }}>{c.class_name}</span>
                <div style={{ flex: 1, background: "#f0f0f0", borderRadius: 3, height: 10 }}>
                  <div
                    style={{
                      background: "#0d5e5e",
                      width: `${Math.round((c.count / maxCount) * 100)}%`,
                      height: 10,
                      borderRadius: 3,
                    }}
                  />
                </div>
                <span style={{ width: 32, textAlign: "right", fontWeight: 600, color: "#0d5e5e", fontSize: 13 }}>
                  {c.count}
                </span>
              </div>
            ))
          )}
        </div>

        {/* Recent jobs */}
        <div style={{ flex: 1.2, background: "white", borderRadius: 8, padding: 20, border: "1px solid #e8e8e8" }}>
          <SectionLabel>Job recenti</SectionLabel>
          {stats.recent_jobs.length === 0 ? (
            <p style={{ color: "#999", fontSize: 13 }}>Nessun job ancora avviato</p>
          ) : (
            <table style={{ width: "100%", fontSize: 12, borderCollapse: "collapse" }}>
              <thead>
                <tr style={{ color: "#888", borderBottom: "1px solid #f0f0f0" }}>
                  <th style={{ textAlign: "left", padding: "4px 6px", fontWeight: 500 }}>File</th>
                  <th style={{ textAlign: "center", padding: "4px 6px", fontWeight: 500 }}>Status</th>
                  <th style={{ textAlign: "right", padding: "4px 6px", fontWeight: 500 }}>Entità</th>
                  <th style={{ textAlign: "right", padding: "4px 6px", fontWeight: 500 }}>Rel.</th>
                  <th style={{ textAlign: "right", padding: "4px 6px", fontWeight: 500 }}>Data</th>
                </tr>
              </thead>
              <tbody>
                {stats.recent_jobs.map((job) => (
                  <tr key={job.id} style={{ borderBottom: "1px solid #f9f9f9" }}>
                    <td style={{ padding: "5px 6px", color: "#333", maxWidth: 150, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {job.file_name ?? "—"}
                    </td>
                    <td style={{ padding: "5px 6px", textAlign: "center" }}>
                      <JobStatusBadge status={job.status} />
                    </td>
                    <td style={{ padding: "5px 6px", textAlign: "right", color: job.entities_created != null ? "#0d5e5e" : "#bbb", fontWeight: job.entities_created != null ? 600 : 400 }}>
                      {job.entities_created ?? "—"}
                    </td>
                    <td style={{ padding: "5px 6px", textAlign: "right", color: job.relations_created != null ? "#0d5e5e" : "#bbb", fontWeight: job.relations_created != null ? 600 : 400 }}>
                      {job.relations_created ?? "—"}
                    </td>
                    <td style={{ padding: "5px 6px", textAlign: "right", color: "#aaa" }}>
                      {new Date(job.created_at).toLocaleDateString("it-IT", { day: "2-digit", month: "2-digit" })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}

function StatCard({ label, value }: { label: string; value: number }) {
  return (
    <div style={{ flex: 1, background: "white", borderRadius: 8, padding: 20, border: "1px solid #e8e8e8", textAlign: "center" }}>
      <div style={{ fontSize: 11, color: "#888", textTransform: "uppercase", letterSpacing: "0.5px", marginBottom: 8 }}>
        {label}
      </div>
      <div style={{ fontSize: 32, fontWeight: 700, color: "#0d5e5e" }}>{value}</div>
    </div>
  );
}

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <div style={{ fontSize: 12, fontWeight: 600, color: "#333", marginBottom: 14, textTransform: "uppercase", letterSpacing: "0.5px" }}>
      {children}
    </div>
  );
}

const STATUS_COLORS: Record<string, { bg: string; color: string; symbol: string }> = {
  completed: { bg: "#f6ffed", color: "#52c41a", symbol: "✓" },
  failed: { bg: "#fff1f0", color: "#ff4d4f", symbol: "✗" },
  running: { bg: "#e6f7ff", color: "#1890ff", symbol: "⟳" },
  pending: { bg: "#fffbe6", color: "#faad14", symbol: "⏳" },
};

function JobStatusBadge({ status }: { status: string }) {
  const style = STATUS_COLORS[status] ?? { bg: "#f5f5f5", color: "#999", symbol: "?" };
  return (
    <span style={{ background: style.bg, color: style.color, borderRadius: 3, padding: "1px 6px", fontSize: 11 }}>
      {style.symbol}
    </span>
  );
}
```

- [ ] **Step 2: Build to verify no type errors**

```bash
cd admin-ui && npm run build
```
Expected: build succeeds.

- [ ] **Step 3: Commit**

```bash
git add admin-ui/src/pages/DashboardPage.tsx
git commit -m "feat(dashboard): add DashboardPage with entity stats and job history"
```

---

### Task 6: GlobalOverviewPage

**Files:**
- Create: `admin-ui/src/pages/GlobalOverviewPage.tsx`

Lists all accessible graphs as cards with entity count, relation count, and last job info. Fetches stats for each graph in parallel.

- [ ] **Step 1: Create `admin-ui/src/pages/GlobalOverviewPage.tsx`**

```tsx
import { useEffect, useState } from "react";
import { Spin } from "antd";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import type { GraphStats, GraphSummary } from "../api/types";

interface Props {
  onGraphSelect: (graphId: string) => void;
  isMaster: boolean;
}

interface GraphCard {
  summary: GraphSummary;
  stats: GraphStats | null;
}

export default function GlobalOverviewPage({ onGraphSelect, isMaster }: Props) {
  const { client } = useAuth();
  const navigate = useNavigate();
  const [cards, setCards] = useState<GraphCard[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!client) return;
    setLoading(true);
    client
      .listGraphs()
      .then(async (graphs) => {
        const statsResults = await Promise.allSettled(
          graphs.map((g) => client.getGraphStats(g.id)),
        );
        setCards(
          graphs.map((g, i) => ({
            summary: g,
            stats: statsResults[i].status === "fulfilled" ? statsResults[i].value : null,
          })),
        );
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [client]);

  if (loading) {
    return (
      <div style={{ display: "flex", justifyContent: "center", paddingTop: 80 }}>
        <Spin size="large" />
      </div>
    );
  }

  const handleSelect = (graphId: string) => {
    onGraphSelect(graphId);
    navigate("/overview");
  };

  const lastJob = (stats: GraphStats | null) => {
    if (!stats || stats.recent_jobs.length === 0) return null;
    return stats.recent_jobs[0];
  };

  return (
    <div style={{ padding: 32, background: "#f8f9fa", minHeight: "100%" }}>
      <h2 style={{ fontSize: 20, fontWeight: 600, color: "#222", marginBottom: 4 }}>I tuoi graph</h2>
      <p style={{ fontSize: 13, color: "#888", marginBottom: 24 }}>
        Seleziona un graph per esplorarlo
      </p>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 16 }}>
        {cards.map(({ summary, stats }) => {
          const job = lastJob(stats);
          return (
            <div
              key={summary.id}
              onClick={() => handleSelect(summary.id)}
              style={{
                width: 220,
                background: "white",
                borderRadius: 8,
                border: "1px solid #e8e8e8",
                padding: 20,
                cursor: "pointer",
                transition: "box-shadow 0.15s",
              }}
              onMouseEnter={(e) => { (e.currentTarget as HTMLDivElement).style.boxShadow = "0 2px 8px rgba(0,0,0,0.1)"; }}
              onMouseLeave={(e) => { (e.currentTarget as HTMLDivElement).style.boxShadow = ""; }}
            >
              <div style={{ fontSize: 15, fontWeight: 600, color: "#0d5e5e", marginBottom: 10, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {summary.name}
              </div>
              <div style={{ fontSize: 12, color: "#666", marginBottom: 6 }}>
                {stats != null
                  ? `${stats.entity_count} entità · ${stats.relation_count} relazioni`
                  : "—"}
              </div>
              <div style={{ fontSize: 11, color: "#aaa" }}>
                {job
                  ? `Ultimo job: ${new Date(job.created_at).toLocaleDateString("it-IT", { day: "2-digit", month: "2-digit" })} ${job.status === "completed" ? "✓" : "✗"}`
                  : "Nessun job"}
              </div>
            </div>
          );
        })}

        {isMaster && (
          <div
            onClick={() => navigate("/create-graph")}
            style={{
              width: 220,
              borderRadius: 8,
              border: "2px dashed #ccc",
              padding: 20,
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              color: "#0d5e5e",
              fontSize: 13,
              fontWeight: 500,
            }}
          >
            + Crea nuovo graph
          </div>
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Build to verify no type errors**

```bash
cd admin-ui && npm run build
```
Expected: build succeeds.

- [ ] **Step 3: Commit**

```bash
git add admin-ui/src/pages/GlobalOverviewPage.tsx
git commit -m "feat(dashboard): add GlobalOverviewPage with graph cards and stats"
```

---

### Task 7: Routing — AppLayout + App.tsx

**Files:**
- Modify: `admin-ui/src/components/layout/AppLayout.tsx`
- Modify: `admin-ui/src/App.tsx`

Adds the Overview tab and `/overview` route. Changes the catch-all to `/overview`.

- [ ] **Step 1: Update `admin-ui/src/components/layout/AppLayout.tsx`**

Replace the `currentPage` detection block (lines 33–38) and the `graphNavOptions` array (lines 41–49):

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
  const graphNavOptions: { label: React.ReactNode; value: string }[] = [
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

- [ ] **Step 2: Update `admin-ui/src/App.tsx`**

Add imports at the top (after existing page imports):
```typescript
import DashboardPage from "./pages/DashboardPage";
import GlobalOverviewPage from "./pages/GlobalOverviewPage";
```

Add `useNavigate` to the React Router import (if not already present):
```typescript
import { BrowserRouter, Routes, Route, Navigate, useNavigate } from "react-router-dom";
```

Inside `AppContent`, after `setSelectedGraph` definition, add:
```typescript
  const navigate = useNavigate();

  const handleGraphSelect = (graphId: string) => {
    setSelectedGraph(graphId);
    navigate("/overview");
  };
```

Add the `/overview` route inside `<Routes>`, **before** the `/retrieval` route:
```typescript
        <Route
          path="/overview"
          element={
            selectedGraph
              ? <DashboardPage graphId={selectedGraph} />
              : <GlobalOverviewPage onGraphSelect={handleGraphSelect} isMaster={isMaster} />
          }
        />
```

Change the catch-all (last route) from:
```typescript
        <Route path="*" element={<Navigate to="/retrieval" replace />} />
```
to:
```typescript
        <Route path="*" element={<Navigate to="/overview" replace />} />
```

Also pass `handleGraphSelect` to `AppLayout` via `onGraphChange` — replace `onGraphChange={setSelectedGraph}` with:
```typescript
        onGraphChange={handleGraphSelect}
```

**Note:** `useNavigate` must be called inside a component that is a descendant of `<BrowserRouter>`. `AppContent` is already inside `<BrowserRouter>` (it's rendered inside `<AuthProvider>` which is inside `App`), so this is safe.

- [ ] **Step 3: Build to verify no type errors**

```bash
cd admin-ui && npm run build
```
Expected: build succeeds with no errors.

- [ ] **Step 4: Run backend lint as final check**

```bash
uv run task lint
```
Expected: no errors.

- [ ] **Step 5: Run all unit tests**

```bash
uv run pytest tests/unit/ -v
```
Expected: all tests pass.

- [ ] **Step 6: Commit**

```bash
git add admin-ui/src/components/layout/AppLayout.tsx admin-ui/src/App.tsx
git commit -m "feat(dashboard): wire /overview route and Overview tab in AppLayout"
```
