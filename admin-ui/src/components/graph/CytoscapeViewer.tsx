import CytoscapeComponent from "react-cytoscapejs";
import type { Core, ElementDefinition, EventObject, NodeSingular, Position } from "cytoscape";
import { useRef, useCallback } from "react";
import { Select } from "antd";

const DRAG_NEIGHBOR_DAMPING = 0.15;
const DRAG_NEIGHBOR_DEPTH = 2;

const LAYOUT_OPTIONS = [
  { label: "Force-Directed (cose)", value: "cose" },
  { label: "Breadthfirst", value: "breadthfirst" },
  { label: "Circle", value: "circle" },
  { label: "Concentric", value: "concentric" },
  { label: "Grid", value: "grid" },
];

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

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const STYLESHEET: any[] = [
  {
    selector: "node",
    style: {
      label: "data(label)",
      "background-color": (ele: { data: (key: string) => string }) =>
        classColor(ele.data("entityClass") || "default"),
      color: "#fff",
      "font-size": "8px",
      "text-valign": "center",
      "text-halign": "center",
      "text-wrap": "ellipsis",
      "text-max-width": "36px",
      "text-overflow-wrap": "anywhere",
      width: 40,
      height: 40,
    },
  },
  {
    selector: "edge",
    style: {
      label: "data(label)",
      "curve-style": "bezier",
      "target-arrow-shape": "triangle",
      "font-size": "7px",
      color: "#555",
      "line-color": "#ccc",
      "target-arrow-color": "#ccc",
      width: 2,
      "edge-text-rotation": "autorotate",
    },
  },
  {
    selector: ":selected",
    style: {
      "border-width": 3,
      "border-color": "#1890ff",
    },
  },
];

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
  elements: ElementDefinition[];
  layout: string;
  layoutKey: number;
  onLayoutChange: (layout: string) => void;
  onSelect: (data: Record<string, unknown> | null) => void;
}

export default function CytoscapeViewer({ elements, layout, layoutKey, onLayoutChange, onSelect }: Props) {
  const cyRef = useRef<Core | null>(null);
  const dragStartPos = useRef<Position | null>(null);

  const handleReady = useCallback(
    (cy: Core) => {
      cyRef.current = cy;
      cy.on("tap", "node, edge", (evt: EventObject) => {
        onSelect(evt.target.data());
      });
      cy.on("tap", (evt: EventObject) => {
        if (evt.target === cy) onSelect(null);
      });
      // Show full label on hover via native title
      cy.on("mouseover", "node", (evt: EventObject) => {
        const container = cy.container();
        if (container) container.title = evt.target.data("label") ?? "";
      });
      cy.on("mouseout", "node", () => {
        const container = cy.container();
        if (container) container.title = "";
      });

      // Physics-like drag: nudge neighboring nodes when a node is dragged
      cy.on("grab", "node", (evt: EventObject) => {
        const node = evt.target as NodeSingular;
        dragStartPos.current = { ...node.position() };
      });

      cy.on("drag", "node", (evt: EventObject) => {
        const node = evt.target as NodeSingular;
        const prev = dragStartPos.current;
        if (!prev) return;

        const curr = node.position();
        const dx = curr.x - prev.x;
        const dy = curr.y - prev.y;
        dragStartPos.current = { ...curr };

        // Collect neighbors up to DRAG_NEIGHBOR_DEPTH hops
        const visited = new Set<string>([node.id()]);
        let frontier: NodeSingular[] = [node];

        for (let depth = 1; depth <= DRAG_NEIGHBOR_DEPTH; depth++) {
          const nextFrontier: NodeSingular[] = [];
          for (const n of frontier) {
            for (const neighbor of n.neighborhood("node").toArray() as NodeSingular[]) {
              if (!visited.has(neighbor.id()) && !neighbor.grabbed()) {
                visited.add(neighbor.id());
                nextFrontier.push(neighbor);
                const factor = DRAG_NEIGHBOR_DAMPING / depth;
                neighbor.shift({ x: dx * factor, y: dy * factor });
              }
            }
          }
          frontier = nextFrontier;
        }
      });

      cy.on("free", "node", () => {
        dragStartPos.current = null;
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
        key={layoutKey}
        elements={elements}
        layout={{ name: layout }}
        stylesheet={STYLESHEET}
        style={{ width: "100%", height: "100%" }}
        cy={(cy) => handleReady(cy)}
      />
    </div>
  );
}
