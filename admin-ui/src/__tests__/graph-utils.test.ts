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
    expect(graph.order).toBe(2);
    expect(graph.size).toBe(1);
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
