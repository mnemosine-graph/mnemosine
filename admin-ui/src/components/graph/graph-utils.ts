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
