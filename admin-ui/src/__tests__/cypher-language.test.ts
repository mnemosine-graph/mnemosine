import { describe, it, expect } from "vitest";
import { buildCompletions } from "../components/query/cypher-language";

describe("buildCompletions", () => {
  it("includes cypher keywords", () => {
    const completions = buildCompletions({ entity_classes: [], relation_types: [], properties: {} });
    const labels = completions.map((c) => c.label);
    expect(labels).toContain("MATCH");
    expect(labels).toContain("WHERE");
    expect(labels).toContain("RETURN");
  });

  it("includes entity classes prefixed with colon", () => {
    const completions = buildCompletions({
      entity_classes: ["Person", "Org"],
      relation_types: [],
      properties: {},
    });
    const labels = completions.map((c) => c.label);
    expect(labels).toContain(":Person");
    expect(labels).toContain(":Org");
  });

  it("includes relation types", () => {
    const completions = buildCompletions({
      entity_classes: [],
      relation_types: ["WORKS_AT"],
      properties: {},
    });
    const labels = completions.map((c) => c.label);
    expect(labels).toContain(":WORKS_AT");
  });
});
