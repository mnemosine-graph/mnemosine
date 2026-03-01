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

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const STYLESHEET: any[] = [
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
    },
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
