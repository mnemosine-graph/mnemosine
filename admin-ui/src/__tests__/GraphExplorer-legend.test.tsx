import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import GraphExplorer from "../pages/GraphExplorer";

const mockCypherQuery = vi.fn();

vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    client: {
      query: vi.fn().mockResolvedValue({ answer: null, subgraph: null, sources: [] }),
      cypherQuery: mockCypherQuery,
    },
    authType: "master_key",
  }),
}));

// Mock SigmaViewer to avoid canvas/WebGL issues in jsdom
vi.mock("../components/graph/SigmaViewer", () => ({
  default: () => <div data-testid="sigma-container" />,
  getQueryHistory: () => [],
  pushQueryHistory: vi.fn(),
  clearQueryHistory: vi.fn(),
}));

describe("GraphExplorer legend click", () => {
  const graphInfo = {
    role: "master" as const,
    entity_classes: ["Person", "Organization"],
    relation_types: ["WORKS_AT"],
    properties: {},
  };

  beforeEach(() => {
    vi.clearAllMocks();
    mockCypherQuery.mockResolvedValue({ rows: [], columns: [], count: 0, formatted: null });
  });

  it("clicking entity class tag fires a Cypher query filtering by that class", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <GraphExplorer graphId="g1" graphInfo={graphInfo} />
      </MemoryRouter>,
    );

    const personTag = screen.getByText("Person");
    await user.click(personTag);

    expect(mockCypherQuery).toHaveBeenCalledWith("g1", {
      cypher: "MATCH (n:`Person`)-[r]-(m) RETURN n, r, m",
      output_format: "json",
    });
  });

  it("clicking different entity class fires query for that class", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <GraphExplorer graphId="g1" graphInfo={graphInfo} />
      </MemoryRouter>,
    );

    const orgTag = screen.getByText("Organization");
    await user.click(orgTag);

    expect(mockCypherQuery).toHaveBeenCalledWith("g1", {
      cypher: "MATCH (n:`Organization`)-[r]-(m) RETURN n, r, m",
      output_format: "json",
    });
  });
});
