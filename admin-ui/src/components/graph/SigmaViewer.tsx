import { useRef, useEffect, useCallback } from "react";
import Sigma from "sigma";
import Graph from "graphology";
import FA2Layout from "graphology-layout-forceatlas2/worker";
import type { SigmaNodeEventPayload, SigmaEdgeEventPayload, SigmaStageEventPayload } from "sigma/types";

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
      enableEdgeEvents: true,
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
          } else {
            res.forceLabel = true;
          }
        } else {
          // Hide edge labels when nothing is hovered (show only on hover)
          res.label = "";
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
    const settleTimer = setTimeout(() => layout.stop(), SETTLE_TIMEOUT_MS);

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
    renderer.on("clickEdge", ({ edge }: SigmaEdgeEventPayload) => {
      const attrs = graph.getEdgeAttributes(edge);
      const [source, target] = graph.extremities(edge);
      onSelect({ id: edge, source, target, ...attrs });
    });
    renderer.on("clickStage", (_e: SigmaStageEventPayload) => {
      onSelect(null);
    });

    // --- Double-click to expand ---
    renderer.on("doubleClickNode", ({ node, event }: SigmaNodeEventPayload) => {
      event.original.preventDefault();
      onExpandNode(node);
    });

    // --- Drag behavior (sigma v3 pattern: downNode + moveBody + upNode/upStage) ---
    renderer.on("downNode", ({ node, event }: SigmaNodeEventPayload) => {
      isDraggingRef.current = true;
      draggedNodeRef.current = node;
      graph.setNodeAttribute(node, "fixed", true);
      // Lock bounding box to prevent camera from panning
      if (!renderer.getCustomBBox()) renderer.setCustomBBox(renderer.getBBox());
      event.preventSigmaDefault();
    });

    renderer.on("moveBody", ({ event }: SigmaStageEventPayload) => {
      if (!isDraggingRef.current || !draggedNodeRef.current) return;
      const pos = renderer.viewportToGraph(event);
      graph.setNodeAttribute(draggedNodeRef.current, "x", pos.x);
      graph.setNodeAttribute(draggedNodeRef.current, "y", pos.y);
      event.preventSigmaDefault();
      event.original.preventDefault();
    });

    const handleDragEnd = () => {
      if (draggedNodeRef.current) {
        graph.setNodeAttribute(draggedNodeRef.current, "fixed", false);
      }
      isDraggingRef.current = false;
      draggedNodeRef.current = null;
      renderer.setCustomBBox(null);
    };
    renderer.on("upNode", handleDragEnd);
    renderer.on("upStage", handleDragEnd);

    return () => {
      clearTimeout(settleTimer);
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
