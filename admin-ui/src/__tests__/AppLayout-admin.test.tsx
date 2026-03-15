import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import AppLayout from "../components/layout/AppLayout";

vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    client: { listGraphs: vi.fn().mockResolvedValue([]) },
    logout: vi.fn(),
  }),
}));

describe("AppLayout admin navigation", () => {
  it("shows API Keys and Role Bindings tabs when authType is master_key", async () => {
    render(
      <MemoryRouter>
        <AppLayout selectedGraph={null} onGraphChange={vi.fn()} canWrite={false} authType="master_key">
          <div>content</div>
        </AppLayout>
      </MemoryRouter>,
    );
    expect(screen.getByText(/api keys/i)).toBeInTheDocument();
    expect(screen.getByText(/role bindings/i)).toBeInTheDocument();
  });

  it("hides admin tabs when authType is api_key", async () => {
    render(
      <MemoryRouter>
        <AppLayout selectedGraph={null} onGraphChange={vi.fn()} canWrite={false} authType="api_key">
          <div>content</div>
        </AppLayout>
      </MemoryRouter>,
    );
    expect(screen.queryByText(/api keys/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/role bindings/i)).not.toBeInTheDocument();
  });

  it("shows Ontology tab when master_key and graph selected", async () => {
    render(
      <MemoryRouter>
        <AppLayout selectedGraph="g1" onGraphChange={vi.fn()} canWrite={true} authType="master_key">
          <div>content</div>
        </AppLayout>
      </MemoryRouter>,
    );
    expect(screen.getByText(/ontology/i)).toBeInTheDocument();
  });

  it("hides Ontology tab for api_key users even with graph selected", async () => {
    render(
      <MemoryRouter>
        <AppLayout selectedGraph="g1" onGraphChange={vi.fn()} canWrite={true} authType="api_key">
          <div>content</div>
        </AppLayout>
      </MemoryRouter>,
    );
    expect(screen.queryByText(/ontology/i)).not.toBeInTheDocument();
  });

  it("hides Ontology tab when no graph is selected even for master_key", async () => {
    render(
      <MemoryRouter>
        <AppLayout selectedGraph={null} onGraphChange={vi.fn()} canWrite={false} authType="master_key">
          <div>content</div>
        </AppLayout>
      </MemoryRouter>,
    );
    expect(screen.queryByText(/ontology/i)).not.toBeInTheDocument();
  });

  it("shows Create Graph tab when authType is master_key", () => {
    render(
      <MemoryRouter>
        <AppLayout selectedGraph={null} onGraphChange={vi.fn()} canWrite={false} authType="master_key">
          <div>content</div>
        </AppLayout>
      </MemoryRouter>,
    );
    expect(screen.getByText(/create graph/i)).toBeInTheDocument();
  });

  it("hides Create Graph tab when authType is api_key", () => {
    render(
      <MemoryRouter>
        <AppLayout selectedGraph={null} onGraphChange={vi.fn()} canWrite={false} authType="api_key">
          <div>content</div>
        </AppLayout>
      </MemoryRouter>,
    );
    expect(screen.queryByText(/create graph/i)).not.toBeInTheDocument();
  });
});
