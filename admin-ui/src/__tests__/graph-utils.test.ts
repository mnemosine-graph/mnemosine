import { describe, it, expect } from "vitest";
import { subgraphToElements, cypherRowsToElements } from "../components/graph/graph-utils";

describe("subgraphToElements", () => {
  it("converts entities and relations to cytoscape elements", () => {
    const subgraph = {
      entities: [
        { id: "1", name: "Alice", class: "Person", properties: { age: 30 } },
        { id: "2", name: "ACME", class: "Organization", properties: {} },
      ],
      relations: [
        { relation: "WORKS_AT", from_id: "1", to_id: "2" },
      ],
    };
    const elements = subgraphToElements(subgraph);
    expect(elements).toHaveLength(3);
    expect(elements[0]).toEqual({
      data: { id: "1", label: "Alice", entityClass: "Person", properties: { age: 30 } },
    });
    expect(elements[2]).toEqual({
      data: { id: "1-WORKS_AT-2", source: "1", target: "2", label: "WORKS_AT" },
    });
  });
});

describe("cypherRowsToElements", () => {
  it("extracts nodes from cypher result objects with id and label", () => {
    const rows = [
      { n: { id: 42, label: "Person", properties: { name: "Bob" } } },
    ];
    const result = cypherRowsToElements(rows);
    expect(result.nodes).toHaveLength(1);
    expect(result.nodes[0].data.label).toBe("Bob");
    expect(result.edges).toHaveLength(0);
    expect(result.scalarRows).toHaveLength(0);
  });

  it("treats rows without graph objects as scalar rows", () => {
    const rows = [{ count: 5, name: "test" }];
    const result2 = cypherRowsToElements(rows);
    expect(result2.nodes).toHaveLength(0);
    expect(result2.scalarRows).toHaveLength(1);
  });
});
