# Replace Cytoscape.js with Sigma.js — Design

**Date:** 2026-03-10
**Goal:** Neo4j Browser-like graph visualization UX using Sigma.js + graphology.

---

## Motivation

Visual style improvement — move from Cytoscape's canvas rendering to Sigma's WebGL rendering for a modern, Neo4j Browser-like look and feel.

## Libraries

| Package | Purpose |
|---------|---------|
| `sigma` | WebGL graph renderer |
| `graphology` | In-memory graph data structure |
| `graphology-layout-forceatlas2` | ForceAtlas2 layout (web worker) |
| `@sigma/node-border` | Optional: bordered node rendering |

**Removed:** `cytoscape`, `react-cytoscapejs`, `@types/cytoscape`, `@types/react-cytoscapejs`

## UX Behavior (Neo4j Browser style)

1. **Layout:** ForceAtlas2 live simulation that settles naturally. No layout selector dropdown.
2. **Drag:** Dragging a node pins it; force simulation keeps running so the rest of the graph reacts organically.
3. **Hover:** Highlight hovered node + its direct neighbors and connecting edges. Dim everything else via Sigma node/edge reducers.
4. **Click:** Select node/edge → populate existing DetailDrawer with data.
5. **Double-click node:** Expand — fetch neighbors from API, merge into graph.
6. **Labels:** Node labels always visible. Edge labels shown on hover or at higher zoom levels.
7. **Colors:** Same entity-class hash-based color palette (10 colors).
8. **Pan/Zoom:** Built-in Sigma camera controls.

## Files Changed

| File | Action |
|------|--------|
| `CytoscapeViewer.tsx` | Delete, replace with `SigmaViewer.tsx` |
| `graph-utils.ts` | Rewrite to produce graphology graph instead of Cytoscape elements |
| `GraphExplorer.tsx` | Update imports, remove layout state/selector, add expand handler |
| `graph-utils.test.ts` | Update assertions for graphology format |
| `package.json` | Swap dependencies |

## SigmaViewer Component Design

```
Props:
  graph: Graph (graphology instance)
  onSelect: (data | null) => void
  onExpandNode: (nodeId: string) => void

Internal:
  - useRef for Sigma instance
  - ForceAtlas2 web worker: start on mount/graph change, stop after settling
  - Node/edge reducers for hover-dim effect
  - Drag behavior via @sigma/node-drag or manual pointer events
  - Click → onSelect, dblclick → onExpandNode
```

## graph-utils Changes

- `subgraphToElements` → `subgraphToGraph`: returns `Graph` instance with nodes/edges added
- `cypherRowsToElements` → `cypherRowsToGraph`: same, returns `{ graph, scalarRows }`
- Node attributes: `{ label, entityClass, color, properties, x, y }` (random initial positions)
- Edge attributes: `{ label, properties }`
