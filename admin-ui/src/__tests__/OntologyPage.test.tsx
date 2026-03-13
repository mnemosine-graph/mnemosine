import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import OntologyPage from "../pages/OntologyPage";

const mockGetOntology = vi.fn();
const mockUploadOntology = vi.fn();

const stableClient = {
  getOntology: mockGetOntology,
  uploadOntology: mockUploadOntology,
};

vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    client: stableClient,
  }),
}));

describe("OntologyPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows current ontology YAML", async () => {
    mockGetOntology.mockResolvedValue({
      yaml_content: "entity_classes:\n  - Person\n  - Organization",
      updated_at: "2026-01-01T00:00:00Z",
    });
    render(<OntologyPage graphId="g1" />);
    await waitFor(() => {
      expect(screen.getByText(/Person/)).toBeInTheDocument();
    });
  });

  it("shows empty state when no ontology exists", async () => {
    mockGetOntology.mockRejectedValue(new Error("404: No ontology found"));
    render(<OntologyPage graphId="g1" />);
    await waitFor(() => {
      expect(screen.getByText(/no ontology/i)).toBeInTheDocument();
    });
  });

  it("switches to edit mode and saves", async () => {
    mockGetOntology.mockResolvedValue({
      yaml_content: "entity_classes:\n  - Person",
      updated_at: "2026-01-01T00:00:00Z",
    });
    mockUploadOntology.mockResolvedValue({ status: "ok" });

    render(<OntologyPage graphId="g1" />);
    await waitFor(() => {
      expect(screen.getByText(/Person/)).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /edit/i }));
    // Should now show a textarea with the YAML content
    const textarea = screen.getByRole("textbox");
    expect(textarea).toHaveValue("entity_classes:\n  - Person");

    await userEvent.clear(textarea);
    await userEvent.type(textarea, "entity_classes:\n  - Animal");
    await userEvent.click(screen.getByRole("button", { name: /save/i }));

    await waitFor(() => {
      expect(mockUploadOntology).toHaveBeenCalledWith("g1", "entity_classes:\n  - Animal");
    });
  });

  it("shows validation error from server on save", async () => {
    mockGetOntology.mockResolvedValue({
      yaml_content: "valid: yaml",
      updated_at: "2026-01-01T00:00:00Z",
    });
    mockUploadOntology.mockImplementation(() => Promise.reject(new Error("422: Invalid YAML")));

    render(<OntologyPage graphId="g1" />);
    await waitFor(() => {
      expect(screen.getByText(/valid: yaml/)).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /edit/i }));
    await userEvent.click(screen.getByRole("button", { name: /save/i }));

    await waitFor(() => {
      expect(screen.getByText(/422/)).toBeInTheDocument();
    });
  });
});
