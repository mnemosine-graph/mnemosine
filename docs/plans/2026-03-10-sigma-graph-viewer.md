# Sigma.js Graph Viewer — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace Cytoscape.js with Sigma.js + graphology for a Neo4j Browser-like graph visualization UX.

**Architecture:** The graph data structure uses graphology (`Graph` class). Sigma.js renders it via WebGL. ForceAtlas2 runs as a web worker for live force-directed layout. Hover dims non-neighbors via Sigma node/edge reducers. Double-click expands a node's neighbors via Cypher query.

**Tech Stack:** sigma, graphology, graphology-layout-forceatlas2, graphology-types

---

### Task 1: Swap npm dependencies

**Files:**
- Modify: `admin-ui/package.json`

**Step 1: Remove Cytoscape packages**

```bash
cd admin-ui && npm uninstall cytoscape react-cytoscapejs @types/cytoscape @types/react-cytoscapejs
```

**Step 2: Install Sigma + graphology packages**

```bash
npm install sigma graphology graphology-layout-forceatlas2 graphology-types
```

**Step 3: Verify install**

```bash
npm ls sigma graphology
```

Expected: both packages listed without errors.

**Step 4: Commit**

```bash
git add package.json package-lock.json
git commit -m "chore(admin-ui): swap cytoscape for sigma + graphology"
```

---

### Task 2: Rewrite graph-utils to produce graphology Graph

**Files:**
- Modify: `admin-ui/src/components/graph/graph-utils.ts`
- Modify: `admin-ui/src/__tests__/graph-utils.test.ts`

**Step 1: Write the failing tests**

Replace `admin-ui/src/__tests__/graph-utils.test.ts` with:

```typescript
import { describe, it, expect } from "vitest";
import { subgraphToGraph, cypherRowsToGraph } from "../components/graph/graph-utils";

describe("subgraphToGraph", () => {
  it("converts entities and relations to a graphology graph", () => {
    const subgraph = {
      entities: [
        { id: "1", name: "Alice", class: "Person", properties: { age: 30 } },
        { id: "2", name: "ACME", class: "Organization", properties: {} },
      ],
      relations: [
        { relation: "WORKS_AT", from_id: "1", to_id: "2" },
      ],
    };
    const graph = subgraphToGraph(subgraph);
    expect(graph.order).toBe(2); // 2 nodes
    expect(graph.size).toBe(1);  // 1 edge
    expect(graph.getNodeAttributes("1")).toMatchObject({
      label: "Alice",
      entityClass: "Person",
      properties: { age: 30 },
    });
    expect(graph.hasEdge("1", "2")).toBe(true);
    expect(graph.getEdgeAttributes(graph.edge("1", "2")!)).toMatchObject({
      label: "WORKS_AT",
    });
  });

  it("assigns random x,y positions and a color", () => {
    const graph = subgraphToGraph({
      entities: [{ id: "1", name: "A", class: "Foo", properties: {} }],
      relations: [],
    });
    const attrs = graph.getNodeAttributes("1");
    expect(typeof attrs.x).toBe("number");
    expect(typeof attrs.y).toBe("number");
    expect(typeof attrs.color).toBe("string");
  });
});

describe("cypherRowsToGraph", () => {
  it("extracts nodes from cypher result objects", () => {
    const rows = [
      { n: { id: 42, label: "Person", properties: { name: "Bob" } } },
    ];
    const result = cypherRowsToGraph(rows);
    expect(result.graph.order).toBe(1);
    expect(result.graph.getNodeAttribute("42", "label")).toBe("Bob");
    expect(result.scalarRows).toHaveLength(0);
  });

  it("treats rows without graph objects as scalar rows", () => {
    const rows = [{ count: 5, name: "test" }];
    const result = cypherRowsToGraph(rows);
    expect(result.graph.order).toBe(0);
    expect(result.scalarRows).toHaveLength(1);
  });
});
```

**Step 2: Run tests to verify they fail**

```bash
cd admin-ui && npx vitest run src/__tests__/graph-utils.test.ts
```

Expected: FAIL — `subgraphToGraph` and `cypherRowsToGraph` not found.

**Step 3: Implement graph-utils.ts**

Replace `admin-ui/src/components/graph/graph-utils.ts` with:

```typescript
import Graph from "graphology";
import type { SubgraphEntity, SubgraphRelation } from "../../api/types";

const CLASS_COLORS = [
  "#1890ff", "#52c41a", "#fa8c16", "#eb2f96", "#722ed1",
  "#13c2c2", "#faad14", "#f5222d", "#2f54eb", "#a0d911",
];

export function classColor(entityClass: string): string {
  let hash = 0;
  for (let i = 0; i < entityClass.length; i++) {
    hash = ((hash << 5) - hash + entityClass.charCodeAt(i)) | 0;
  }
  return CLASS_COLORS[Math.abs(hash) % CLASS_COLORS.length];
}

interface Subgraph {
  entities: SubgraphEntity[];
  relations: SubgraphRelation[];
}

export function subgraphToGraph(subgraph: Subgraph): Graph {
  const graph = new Graph();

  for (const e of subgraph.entities) {
    graph.addNode(e.id, {
      label: e.name,
      entityClass: e.class,
      color: classColor(e.class),
      size: 10,
      properties: e.properties,
      x: Math.random() * 100,
      y: Math.random() * 100,
    });
  }

  for (const r of subgraph.relations) {
    const edgeKey = `${r.from_id}-${r.relation}-${r.to_id}`;
    if (!graph.hasEdge(edgeKey)) {
      graph.addEdgeWithKey(edgeKey, r.from_id, r.to_id, {
        label: r.relation,
      });
    }
  }

  return graph;
}

// --- Cypher result parsing ---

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

function addNodeFromCypher(graph: Graph, obj: GraphObject): void {
  const id = String(obj.id);
  if (!graph.hasNode(id)) {
    const name = (obj.properties.name as string) ?? obj.label;
    graph.addNode(id, {
      label: name,
      entityClass: obj.label,
      color: classColor(obj.label),
      size: 10,
      properties: obj.properties,
      x: Math.random() * 100,
      y: Math.random() * 100,
    });
  }
}

function addEdgeFromCypher(graph: Graph, obj: EdgeObject): void {
  const id = String(obj.id);
  const source = String(obj.start_id);
  const target = String(obj.end_id);
  if (!graph.hasEdge(id) && graph.hasNode(source) && graph.hasNode(target)) {
    graph.addEdgeWithKey(id, source, target, {
      label: obj.label,
      properties: obj.properties ?? {},
    });
  }
}

export function cypherRowsToGraph(rows: Record<string, unknown>[]): {
  graph: Graph;
  scalarRows: Record<string, unknown>[];
} {
  const graph = new Graph();
  const scalarRows: Record<string, unknown>[] = [];

  // Two passes: nodes first, then edges (edges need both endpoints to exist)
  const pendingEdges: EdgeObject[] = [];

  for (const row of rows) {
    let hasGraphObj = false;
    for (const val of Object.values(row)) {
      if (isNode(val)) {
        hasGraphObj = true;
        addNodeFromCypher(graph, val);
      } else if (isEdge(val)) {
        hasGraphObj = true;
        pendingEdges.push(val);
      } else if (Array.isArray(val)) {
        for (const item of val) {
          if (isNode(item)) {
            hasGraphObj = true;
            addNodeFromCypher(graph, item);
          } else if (isEdge(item)) {
            hasGraphObj = true;
            pendingEdges.push(item);
          }
        }
      }
    }
    if (!hasGraphObj) scalarRows.push(row);
  }

  for (const e of pendingEdges) {
    addEdgeFromCypher(graph, e);
  }

  return { graph, scalarRows };
}
```

**Step 4: Run tests to verify they pass**

```bash
cd admin-ui && npx vitest run src/__tests__/graph-utils.test.ts
```

Expected: all 4 tests PASS.

**Step 5: Commit**

```bash
git add src/components/graph/graph-utils.ts src/__tests__/graph-utils.test.ts
git commit -m "refactor(admin-ui): rewrite graph-utils for graphology"
```

---

### Task 3: Create SigmaViewer component

**Files:**
- Create: `admin-ui/src/components/graph/SigmaViewer.tsx`
- Delete: `admin-ui/src/components/graph/CytoscapeViewer.tsx`

**Step 1: Create SigmaViewer.tsx**

```tsx
import { useRef, useEffect, useCallback } from "react";
import Sigma from "sigma";
import Graph from "graphology";
import FA2Layout from "graphology-layout-forceatlas2/worker";
import type { SigmaNodeEventPayload, SigmaStageEventPayload } from "sigma/types";

const QUERY_HISTORY_KEY = "mnemosine_query_history";
const MAX_HISTORY = 20;

export function getQueryHistory(): string[] {
  try {
    const raw = localStorage.getItem(QUERY_HISTORY_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

export function pushQueryHistory(query: string): void {
  const history = getQueryHistory().filter((q) => q !== query);
  history.unshift(query);
  localStorage.setItem(QUERY_HISTORY_KEY, JSON.stringify(history.slice(0, MAX_HISTORY)));
}

export function clearQueryHistory(): void {
  localStorage.removeItem(QUERY_HISTORY_KEY);
}

interface Props {
  graph: Graph;
  onSelect: (data: Record<string, unknown> | null) => void;
  onExpandNode: (nodeId: string) => void;
}

const SETTLE_TIMEOUT_MS = 5000;
const DIM_COLOR = "#e0e0e0";
const EDGE_DEFAULT_COLOR = "#cccccc";

export default function SigmaViewer({ graph, onSelect, onExpandNode }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const sigmaRef = useRef<Sigma | null>(null);
  const layoutRef = useRef<FA2Layout | null>(null);
  const hoveredNodeRef = useRef<string | null>(null);
  const draggedNodeRef = useRef<string | null>(null);
  const isDraggingRef = useRef(false);

  // Cleanup helper
  const cleanup = useCallback(() => {
    layoutRef.current?.kill();
    layoutRef.current = null;
    sigmaRef.current?.kill();
    sigmaRef.current = null;
  }, []);

  useEffect(() => {
    if (!containerRef.current) return;
    cleanup();

    const renderer = new Sigma(graph, containerRef.current, {
      renderEdgeLabels: true,
      defaultEdgeColor: EDGE_DEFAULT_COLOR,
      defaultEdgeType: "arrow",
      labelRenderedSizeThreshold: 6,
      nodeReducer: (node, data) => {
        const res = { ...data };
        const hovered = hoveredNodeRef.current;
        if (hovered && hovered !== node && !graph.hasEdge(hovered, node) && !graph.hasEdge(node, hovered)) {
          res.color = DIM_COLOR;
          res.label = "";
        }
        return res;
      },
      edgeReducer: (edge, data) => {
        const res = { ...data };
        const hovered = hoveredNodeRef.current;
        if (hovered) {
          const [source, target] = graph.extremities(edge);
          if (source !== hovered && target !== hovered) {
            res.color = DIM_COLOR;
            res.hidden = true;
          }
        }
        return res;
      },
    });

    sigmaRef.current = renderer;

    // --- ForceAtlas2 layout ---
    const layout = new FA2Layout(graph, {
      settings: {
        gravity: 1,
        scalingRatio: 10,
        barnesHutOptimize: graph.order > 100,
      },
    });
    layout.start();
    layoutRef.current = layout;

    // Stop layout after settling
    const timer = setTimeout(() => layout.stop(), SETTLE_TIMEOUT_MS);

    // --- Hover ---
    renderer.on("enterNode", ({ node }: SigmaNodeEventPayload) => {
      hoveredNodeRef.current = node;
      renderer.refresh();
    });
    renderer.on("leaveNode", () => {
      hoveredNodeRef.current = null;
      renderer.refresh();
    });

    // --- Click to select ---
    renderer.on("clickNode", ({ node }: SigmaNodeEventPayload) => {
      const attrs = graph.getNodeAttributes(node);
      onSelect({ id: node, ...attrs });
    });
    renderer.on("clickStage", (_e: SigmaStageEventPayload) => {
      onSelect(null);
    });

    // --- Double-click to expand ---
    renderer.on("doubleClickNode", ({ node, event }: SigmaNodeEventPayload) => {
      event.original.preventDefault();
      onExpandNode(node);
    });

    // --- Drag behavior ---
    renderer.on("downNode", ({ node, event }: SigmaNodeEventPayload) => {
      isDraggingRef.current = true;
      draggedNodeRef.current = node;
      // Pin node so layout doesn't move it
      graph.setNodeAttribute(node, "fixed", true);
      // Prevent sigma camera from panning
      renderer.getCamera().disable();
      // If layout stopped, restart it for organic reaction
      if (!layoutRef.current?.isRunning()) {
        layoutRef.current?.start();
        // Re-stop after a bit
        setTimeout(() => {
          if (!isDraggingRef.current) layoutRef.current?.stop();
        }, 3000);
      }
    });

    // mousemove on the container for drag
    const mousemoveHandler = (e: MouseEvent) => {
      if (!isDraggingRef.current || !draggedNodeRef.current || !sigmaRef.current) return;
      const pos = sigmaRef.current.viewportToGraph({
        x: e.offsetX,
        y: e.offsetY,
      });
      graph.setNodeAttribute(draggedNodeRef.current, "x", pos.x);
      graph.setNodeAttribute(draggedNodeRef.current, "y", pos.y);
    };

    const mouseupHandler = () => {
      if (draggedNodeRef.current) {
        graph.removeNodeAttribute(draggedNodeRef.current, "fixed");
      }
      isDraggingRef.current = false;
      draggedNodeRef.current = null;
      renderer.getCamera().enable();
    };

    containerRef.current.addEventListener("mousemove", mousemoveHandler);
    containerRef.current.addEventListener("mouseup", mouseupHandler);

    return () => {
      clearTimeout(timer);
      containerRef.current?.removeEventListener("mousemove", mousemoveHandler);
      containerRef.current?.removeEventListener("mouseup", mouseupHandler);
      cleanup();
    };
  }, [graph, onSelect, onExpandNode, cleanup]);

  return (
    <div
      ref={containerRef}
      style={{ width: "100%", height: "100%" }}
      data-testid="sigma-container"
    />
  );
}
```

**Step 2: Delete CytoscapeViewer.tsx**

```bash
cd admin-ui && rm src/components/graph/CytoscapeViewer.tsx
```

**Step 3: Verify build compiles (will fail until Task 4 updates GraphExplorer)**

Skip build check — proceed to Task 4.

**Step 4: Commit**

```bash
git add src/components/graph/SigmaViewer.tsx
git rm src/components/graph/CytoscapeViewer.tsx
git commit -m "feat(admin-ui): add SigmaViewer component, remove CytoscapeViewer"
```

---

### Task 4: Update GraphExplorer to use SigmaViewer

**Files:**
- Modify: `admin-ui/src/pages/GraphExplorer.tsx`

**Step 1: Rewrite GraphExplorer.tsx**

Key changes:
- Import `Graph` from graphology instead of `ElementDefinition` from cytoscape
- Import `SigmaViewer` instead of `CytoscapeViewer`
- Import `classColor` from `graph-utils` (moved there in Task 2)
- Import `getQueryHistory`, `pushQueryHistory`, `clearQueryHistory` from `SigmaViewer`
- State: `graph: Graph | null` replaces `elements: ElementDefinition[]`
- Remove `layout`, `layoutKey` state
- Remove `onLayoutChange` prop
- Add `handleExpandNode` callback that runs a Cypher query for neighbors and merges results
- Pass `graph`, `onSelect`, `onExpandNode` to SigmaViewer

Replace `admin-ui/src/pages/GraphExplorer.tsx` with:

```tsx
import { useState, useEffect, useCallback, useMemo } from "react";
import { Tabs, Table, Tag, Typography, message, Spin, Select, Button } from "antd";
import { DeleteOutlined } from "@ant-design/icons";
import Graph from "graphology";
import { useAuth } from "../hooks/useAuth";
import type { QueryRequest, GraphInfo, CypherQueryResponse } from "../api/types";
import TextQueryPanel from "../components/query/TextQueryPanel";
import CypherEditor from "../components/query/CypherEditor";
import SigmaViewer, { getQueryHistory, pushQueryHistory, clearQueryHistory } from "../components/graph/SigmaViewer";
import DetailDrawer from "../components/graph/DetailDrawer";
import { subgraphToGraph, cypherRowsToGraph, classColor } from "../components/graph/graph-utils";

interface Props {
  graphId: string;
  graphInfo: GraphInfo | null;
}

export default function GraphExplorer({ graphId, graphInfo }: Props) {
  const { client } = useAuth();
  const [graph, setGraph] = useState<Graph | null>(null);
  const [scalarRows, setScalarRows] = useState<Record<string, unknown>[]>([]);
  const [scalarColumns, setScalarColumns] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<Record<string, unknown> | null>(null);
  const [currentQuery, setCurrentQuery] = useState<string | null>(null);
  const [historyVersion, setHistoryVersion] = useState(0);

  const queryHistory = useMemo(() => getQueryHistory(), [currentQuery, historyVersion]);

  useEffect(() => {
    if (currentQuery) pushQueryHistory(currentQuery);
  }, [currentQuery]);

  const handleClearHistory = useCallback(() => {
    clearQueryHistory();
    setHistoryVersion((v) => v + 1);
  }, []);

  const handleTextQuery = useCallback(
    async (req: QueryRequest) => {
      if (!client) return;
      setLoading(true);
      setScalarRows([]);
      setCurrentQuery(req.query);
      try {
        const resp = await client.query(graphId, req);
        if (resp.subgraph && typeof resp.subgraph === "object") {
          const sub = resp.subgraph as { entities: []; relations: [] };
          setGraph(subgraphToGraph(sub));
        } else {
          setGraph(null);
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
      setCurrentQuery(cypher);
      try {
        const resp: CypherQueryResponse = await client.cypherQuery(graphId, {
          cypher,
          output_format: "json",
        });
        const { graph: g, scalarRows: sRows } = cypherRowsToGraph(resp.rows);
        if (g.order > 0) {
          setGraph(g);
          setScalarRows(sRows);
        } else {
          setGraph(null);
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

  const handleExpandNode = useCallback(
    async (nodeId: string) => {
      if (!client || !graph) return;
      try {
        const cypher = `SELECT * FROM cypher('${graphId}', $$ MATCH (n)-[r]-(m) WHERE id(n) = ${nodeId} RETURN n, r, m $$) AS (n agtype, r agtype, m agtype)`;
        const resp: CypherQueryResponse = await client.cypherQuery(graphId, {
          cypher,
          output_format: "json",
        });
        const { graph: newGraph } = cypherRowsToGraph(resp.rows);
        // Merge new nodes/edges into existing graph
        newGraph.forEachNode((node, attrs) => {
          if (!graph.hasNode(node)) {
            graph.addNode(node, attrs);
          }
        });
        newGraph.forEachEdge((edge, attrs, source, target) => {
          if (!graph.hasEdge(edge) && graph.hasNode(source) && graph.hasNode(target)) {
            graph.addEdgeWithKey(edge, source, target, attrs);
          }
        });
        // Trigger re-render by creating a new reference
        setGraph(graph.copy());
      } catch (err) {
        message.error(String(err));
      }
    },
    [client, graphId, graph],
  );

  const handleQuerySelect = useCallback(
    (query: string) => {
      const upper = query.trimStart().toUpperCase();
      if (upper.startsWith("MATCH") || upper.startsWith("RETURN") || upper.startsWith("CREATE") || upper.startsWith("OPTIONAL")) {
        handleCypherQuery(query);
      } else {
        handleTextQuery({
          query,
          strategy: "hybrid",
          options: { max_hops: 2, top_k: 10 },
          generate: false,
          output_format: "json",
        });
      }
    },
    [handleTextQuery, handleCypherQuery],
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
      children: <CypherEditor schema={graphInfo} onSubmit={handleCypherQuery} loading={loading} />,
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
        {graphInfo && graphInfo.entity_classes.length > 0 && (
          <div style={{ marginTop: 16, padding: "8px 12px", background: "#fafafa", borderRadius: 6 }}>
            <Typography.Text type="secondary" style={{ fontSize: 11, display: "block", marginBottom: 6 }}>
              Entity Classes
            </Typography.Text>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
              {graphInfo.entity_classes.map((cls) => (
                <Tag key={cls} color={classColor(cls)} style={{ margin: 0, fontSize: 11 }}>
                  {cls}
                </Tag>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Main canvas */}
      <div style={{ flex: 1, position: "relative", display: "flex", flexDirection: "column" }}>
        {queryHistory.length > 0 && (
          <div style={{ padding: "8px 12px", borderBottom: "1px solid #f0f0f0", display: "flex", gap: 8, alignItems: "center" }}>
            <Select
              placeholder="Query history"
              value={currentQuery ?? undefined}
              onChange={(val) => handleQuerySelect(val)}
              options={queryHistory.map((q) => ({
                label: q.length > 60 ? q.slice(0, 60) + "..." : q,
                value: q,
              }))}
              style={{ flex: 1, maxWidth: 500 }}
              size="small"
              allowClear
            />
            <Button
              size="small"
              icon={<DeleteOutlined />}
              onClick={handleClearHistory}
              title="Clear query history"
            />
          </div>
        )}
        <div style={{ flex: 1, position: "relative" }}>
          <Spin spinning={loading} style={{ position: "absolute", top: "50%", left: "50%", zIndex: 10 }}>
            <div />
          </Spin>
          {graph && graph.order > 0 ? (
            <SigmaViewer
              graph={graph}
              onSelect={setSelected}
              onExpandNode={handleExpandNode}
            />
          ) : (
            !loading && (
              <div style={{ display: "flex", justifyContent: "center", alignItems: "center", height: "100%", color: "#999" }}>
                Run a query to see the graph
              </div>
            )
          )}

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
      </div>

      <DetailDrawer data={selected} onClose={() => setSelected(null)} />
    </div>
  );
}
```

**Step 2: Build and verify**

```bash
cd admin-ui && npx tsc --noEmit
```

Expected: no type errors.

**Step 3: Run all tests**

```bash
cd admin-ui && npx vitest run
```

Expected: all tests pass.

**Step 4: Commit**

```bash
git add src/pages/GraphExplorer.tsx
git commit -m "feat(admin-ui): update GraphExplorer to use SigmaViewer"
```

---

### Task 5: Manual smoke test and cleanup

**Step 1: Start dev server**

```bash
cd admin-ui && npm run dev
```

**Step 2: Manual verification checklist**

- [ ] Graph renders with nodes and edges after a query
- [ ] Nodes are colored by entity class
- [ ] ForceAtlas2 layout animates and settles
- [ ] Hovering a node dims non-neighbors
- [ ] Clicking a node opens the DetailDrawer
- [ ] Clicking the background closes the DetailDrawer
- [ ] Dragging a node moves it, rest of graph reacts
- [ ] Double-clicking a node expands its neighbors
- [ ] Query history still works

**Step 3: Fix any issues found during smoke test**

**Step 4: Final commit**

```bash
git add -A
git commit -m "feat(admin-ui): complete cytoscape to sigma.js migration"
```
