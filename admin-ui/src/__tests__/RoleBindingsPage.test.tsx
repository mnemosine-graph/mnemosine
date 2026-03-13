import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import RoleBindingsPage from "../pages/RoleBindingsPage";

const mockListRoleBindings = vi.fn();
const mockCreateRoleBinding = vi.fn();
const mockDeleteRoleBinding = vi.fn();
const mockListApiKeys = vi.fn();
const mockListGraphs = vi.fn();

vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    client: {
      listRoleBindings: mockListRoleBindings,
      createRoleBinding: mockCreateRoleBinding,
      deleteRoleBinding: mockDeleteRoleBinding,
      listApiKeys: mockListApiKeys,
      listGraphs: mockListGraphs,
    },
  }),
}));

describe("RoleBindingsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockListApiKeys.mockResolvedValue([]);
    mockListGraphs.mockResolvedValue([]);
  });

  it("renders table with role bindings", async () => {
    mockListRoleBindings.mockResolvedValue([
      { id: "rb1", api_key: "key-1", graph_id: "g1", role: "reader", created_at: "2026-01-01T00:00:00Z" },
    ]);
    render(<RoleBindingsPage />);
    await waitFor(() => {
      expect(screen.getByText("key-1")).toBeInTheDocument();
      expect(screen.getByText("g1")).toBeInTheDocument();
      expect(screen.getByText("reader")).toBeInTheDocument();
    });
  });

  it("shows empty state when no bindings exist", async () => {
    mockListRoleBindings.mockResolvedValue([]);
    render(<RoleBindingsPage />);
    await waitFor(() => {
      expect(screen.getAllByText(/no data/i).length).toBeGreaterThan(0);
    });
  });

  it("opens create modal with form fields", async () => {
    mockListRoleBindings.mockResolvedValue([]);
    mockListApiKeys.mockResolvedValue([{ key: "key-1", name: "Prod", created_at: "" }]);
    mockListGraphs.mockResolvedValue([{ id: "g1", name: "Medical KG", created_at: "" }]);

    render(<RoleBindingsPage />);

    await userEvent.click(screen.getByRole("button", { name: /create/i }));
    const modal = await screen.findByRole("dialog");
    expect(modal).toBeInTheDocument();
  });

  it("deletes a role binding after confirmation", async () => {
    mockListRoleBindings.mockResolvedValue([
      { id: "rb1", api_key: "key-1", graph_id: "g1", role: "reader", created_at: "2026-01-01T00:00:00Z" },
    ]);
    mockDeleteRoleBinding.mockResolvedValue(undefined);

    render(<RoleBindingsPage />);
    await waitFor(() => {
      expect(screen.getByText("key-1")).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /delete/i }));
    const confirmBtn = await screen.findByRole("button", { name: /yes/i });
    await userEvent.click(confirmBtn);

    await waitFor(() => {
      expect(mockDeleteRoleBinding).toHaveBeenCalledWith("rb1");
    });
  });

  it("shows error when list fails", async () => {
    mockListRoleBindings.mockRejectedValue(new Error("401: Unauthorized"));
    render(<RoleBindingsPage />);
    await waitFor(() => {
      expect(screen.getByText(/failed to load/i)).toBeInTheDocument();
    });
  });
});
