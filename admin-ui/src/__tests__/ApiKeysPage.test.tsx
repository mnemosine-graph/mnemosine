import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ApiKeysPage from "../pages/ApiKeysPage";

// Mock useAuth to provide a fake client
const mockListApiKeys = vi.fn();
const mockCreateApiKey = vi.fn();
const mockRevokeApiKey = vi.fn();

vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    client: {
      listApiKeys: mockListApiKeys,
      createApiKey: mockCreateApiKey,
      revokeApiKey: mockRevokeApiKey,
    },
  }),
}));

describe("ApiKeysPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders table with API keys from server", async () => {
    mockListApiKeys.mockResolvedValue([
      { key: "key-abc", name: "Production", created_at: "2026-01-01T00:00:00Z" },
    ]);
    render(<ApiKeysPage />);
    await waitFor(() => {
      expect(screen.getByText("Production")).toBeInTheDocument();
    });
    expect(screen.getByText("key-abc")).toBeInTheDocument();
  });

  it("shows empty state when no API keys exist", async () => {
    mockListApiKeys.mockResolvedValue([]);
    render(<ApiKeysPage />);
    await waitFor(() => {
      expect(screen.getAllByText(/no data/i).length).toBeGreaterThan(0);
    });
  });

  it("creates a new API key and refreshes list", async () => {
    mockListApiKeys.mockResolvedValue([]);
    mockCreateApiKey.mockResolvedValue({ key: "new-key-123", name: "Staging" });
    render(<ApiKeysPage />);

    await userEvent.click(screen.getByRole("button", { name: /create/i }));
    const modal = await screen.findByRole("dialog");
    const input = within(modal).getByPlaceholderText(/name/i);
    await userEvent.type(input, "Staging");
    await userEvent.click(within(modal).getByRole("button", { name: /ok/i }));

    await waitFor(() => {
      expect(mockCreateApiKey).toHaveBeenCalledWith("Staging");
    });
    // Should show success with the new key
    await waitFor(() => {
      expect(screen.getByText("new-key-123")).toBeInTheDocument();
    });
  });

  it("revokes an API key after confirmation", async () => {
    mockListApiKeys.mockResolvedValue([
      { key: "key-to-revoke", name: "Old Key", created_at: "2026-01-01T00:00:00Z" },
    ]);
    mockRevokeApiKey.mockResolvedValue(undefined);
    render(<ApiKeysPage />);

    await waitFor(() => {
      expect(screen.getByText("Old Key")).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole("button", { name: /revoke/i }));
    // Confirm in the popconfirm
    const confirmBtn = await screen.findByRole("button", { name: /yes/i });
    await userEvent.click(confirmBtn);

    await waitFor(() => {
      expect(mockRevokeApiKey).toHaveBeenCalledWith("key-to-revoke");
    });
  });

  it("shows error alert when list fails", async () => {
    mockListApiKeys.mockRejectedValue(new Error("401: Unauthorized"));
    render(<ApiKeysPage />);
    await waitFor(() => {
      expect(screen.getByText(/failed to load/i)).toBeInTheDocument();
    });
  });
});
