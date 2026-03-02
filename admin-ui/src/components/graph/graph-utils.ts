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
      } else if (Array.isArray(val)) {
        // Path: alternating [vertex, edge, vertex, edge, vertex]
        for (const item of val) {
          if (isNode(item)) {
            hasGraphObj = true;
            const id = String(item.id);
            if (!nodesMap.has(id)) {
              nodesMap.set(id, {
                data: {
                  id,
                  label: (item.properties.name as string) ?? item.label,
                  entityClass: item.label,
                  properties: item.properties,
                },
              });
            }
          } else if (isEdge(item)) {
            hasGraphObj = true;
            const id = String(item.id);
            if (!edgesMap.has(id)) {
              edgesMap.set(id, {
                data: {
                  id,
                  source: String(item.start_id),
                  target: String(item.end_id),
                  label: item.label,
                },
              });
            }
          }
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
