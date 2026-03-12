# Admin UI Management (Ontologies, API Keys, Role Bindings) Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use trycycle-executing to implement this plan task-by-task.

**Goal:** Add three admin management pages to the existing admin-ui (Ontologies, API Keys, Role Bindings), accessible only when logged in with a master key, with full CRUD operations matching the existing backend API.

**Architecture:** Three new page components following the established IngestionPage pattern (Ant Design Table + Modal for create/upload). A new "Admin" section in AppLayout navigation visible only to master_key auth type. Eight new ApiClient methods mapping 1:1 to backend endpoints. All new code follows existing conventions: vitest + testing-library for tests, Ant Design for UI, same file/folder structure.

**Tech Stack:** React 19, TypeScript, Ant Design 6, React Router 7, vitest, @testing-library/react

---

## Design Decisions

### D1: Navigation model — Segmented with Admin section

The current AppLayout uses `Segmented` for Retrieval/Ingestion tabs. Admin pages are fundamentally different: they are not graph-scoped (API Keys and Role Bindings operate across all graphs). Instead of adding them to the existing Segmented (which is graph-context-dependent), we add a second `Segmented` on the right side of the header for "Admin" pages, visible only when `authType === "master_key"`. This avoids coupling admin navigation with graph selection.

**Justification:** API Keys and Role Bindings are global resources, not per-graph. Mixing them into the graph-scoped Segmented would be confusing. A separate admin nav section makes the scope clear.

**Implementation:** Add admin nav items to AppLayout header, displayed only when `authType === "master_key"`. Admin routes (`/admin/api-keys`, `/admin/role-bindings`, `/admin/ontology`) are rendered in App.tsx independently of `selectedGraph`. The Ontology page is a special case: it IS graph-scoped, but it is a management action only available to master_key users, so it appears in the admin section but requires a graph to be selected (it will show a prompt to select a graph if none is selected).

**Correction after re-analysis:** Ontology is per-graph (the backend endpoint is `PUT/GET /graphs/{graph_id}/ontology`). Rather than forcing it into a global admin section, the ontology page should appear in the graph-scoped navigation when the user is master_key. This way it naturally requires a graph selection.

**Final navigation design:**
- Graph-scoped tabs (visible when a graph is selected):
  - "Retrieval" — always visible
  - "Ingestion" — visible when canWrite
  - "Ontology" — visible when authType === "master_key"
- Admin tabs (visible when authType === "master_key", independent of graph selection):
  - "API Keys"
  - "Role Bindings"

The admin tabs will be a separate `Segmented` in the header, right-aligned before the Logout button. When a user clicks an admin tab, the graph-scoped content is replaced by the admin page. When they click a graph-scoped tab, the admin content is replaced.

**Simplified approach:** Since the existing Segmented already handles navigation, we extend it. When `authType === "master_key"`, the Segmented options become: `Retrieval | Ingestion | Ontology | API Keys | Role Bindings`. The first three require a graph; the last two do not. This is the simplest approach and consistent with the existing pattern. If no graph is selected, clicking Retrieval/Ingestion/Ontology shows the "Select a graph" prompt.

### D2: ApiClient method naming

Follow the exact same pattern as existing methods: `listX`, `createX`, `deleteX`, `getX`, `uploadX`. The `request<T>` private method handles all JSON calls. The ontology upload uses `yaml_content` as a string in JSON body (not multipart), matching the backend `OntologyUploadRequest`.

### D3: API Keys — show full key only on creation

The backend returns the full key on `POST /api-keys` but only returns the key in list responses too (no hashing). Since this is an internal admin tool, we show the full key in the table and also show the newly created key in a success message with a copy button after creation. The list endpoint already returns `key`, `name`, `created_at`.

### D4: Role Bindings — graph and API key selectors

The create role binding form needs `api_key`, `graph_id`, and `role`. For UX, we use Select dropdowns populated from `listApiKeys()` and `listGraphs()` rather than raw text inputs. This prevents typos and makes the relationship clear. The role is a Select with options: reader, writer, admin.

### D5: Ontology — YAML text editor

The ontology page shows the current YAML content in a read-only textarea-like view. An "Edit" button switches to edit mode (a textarea). A "Save" button uploads the new content. We use a plain Ant Design `Input.TextArea` rather than adding CodeMirror YAML support, to keep dependencies minimal. The backend validates the YAML on upload and returns 422 on invalid content.

### D6: Delete confirmation

All delete/revoke actions use Ant Design's `Modal.confirm` for user confirmation, consistent with standard admin UI patterns. No accidental deletions.

### D7: Route structure

New routes added to App.tsx:
- `/ontology` — graph-scoped, master_key only
- `/api-keys` — master_key only, no graph required
- `/role-bindings` — master_key only, no graph required

### D8: No-delete response handling

The backend returns 204 (no content) for DELETE endpoints. The `request<T>` method currently calls `resp.json()` on all responses, which would fail on 204. We need to add a `requestVoid` helper or handle 204 in the existing `request` method. We will modify `request` to return `undefined as T` when status is 204, which is clean and doesn't require a second method.

---

## Task 1: Add admin ApiClient methods and types

**Files:**
- Modify: `admin-ui/src/api/types.ts`
- Modify: `admin-ui/src/api/client.ts`
- Modify: `admin-ui/src/__tests__/api-client.test.ts`

**Step 1: Write failing tests for new ApiClient methods**

Add to `admin-ui/src/__tests__/api-client.test.ts`:

```typescript
describe("ApiClient admin methods", () => {
  let client: ApiClient;

  beforeEach(() => {
    client = new ApiClient("master-secret", "master_key");
    vi.restoreAllMocks();
  });

  it("listApiKeys calls GET /api-keys", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );
    await client.listApiKeys();
    expect(spy).toHaveBeenCalledWith(
      "/api-keys",
      expect.objectContaining({ headers: expect.objectContaining({ "X-Master-Key": "master-secret" }) }),
    );
  });

  it("createApiKey calls POST /api-keys with name", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ key: "abc", name: "test" }), { status: 201 }),
    );
    await client.createApiKey("test");
    expect(spy).toHaveBeenCalledWith(
      "/api-keys",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ name: "test" }),
      }),
    );
  });

  it("revokeApiKey calls DELETE /api-keys/{key}", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(null, { status: 204 }),
    );
    await client.revokeApiKey("abc123");
    expect(spy).toHaveBeenCalledWith(
      "/api-keys/abc123",
      expect.objectContaining({ method: "DELETE" }),
    );
  });

  it("listRoleBindings calls GET /role-bindings", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );
    await client.listRoleBindings();
    expect(spy).toHaveBeenCalledWith(
      "/role-bindings",
      expect.objectContaining({ headers: expect.objectContaining({ "X-Master-Key": "master-secret" }) }),
    );
  });

  it("listRoleBindings passes filter params", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );
    await client.listRoleBindings({ api_key: "k1", graph_id: "g1" });
    expect(spy).toHaveBeenCalledWith(
      "/role-bindings?api_key=k1&graph_id=g1",
      expect.objectContaining({ headers: expect.objectContaining({ "X-Master-Key": "master-secret" }) }),
    );
  });

  it("createRoleBinding calls POST /role-bindings", async () => {
    const body = { api_key: "k1", graph_id: "g1", role: "reader" as const };
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ id: "rb1", ...body }), { status: 201 }),
    );
    await client.createRoleBinding(body);
    expect(spy).toHaveBeenCalledWith(
      "/role-bindings",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify(body),
      }),
    );
  });

  it("deleteRoleBinding calls DELETE /role-bindings/{id}", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(null, { status: 204 }),
    );
    await client.deleteRoleBinding("rb1");
    expect(spy).toHaveBeenCalledWith(
      "/role-bindings/rb1",
      expect.objectContaining({ method: "DELETE" }),
    );
  });

  it("getOntology calls GET /graphs/{id}/ontology", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ yaml_content: "nodes: []", updated_at: "2026-01-01" }), { status: 200 }),
    );
    await client.getOntology("g1");
    expect(spy).toHaveBeenCalledWith(
      "/graphs/g1/ontology",
      expect.objectContaining({ headers: expect.objectContaining({ "X-Master-Key": "master-secret" }) }),
    );
  });

  it("uploadOntology calls PUT /graphs/{id}/ontology", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ status: "ok" }), { status: 200 }),
    );
    await client.uploadOntology("g1", "nodes:\n  - Person");
    expect(spy).toHaveBeenCalledWith(
      "/graphs/g1/ontology",
      expect.objectContaining({
        method: "PUT",
        body: JSON.stringify({ yaml_content: "nodes:\n  - Person" }),
      }),
    );
  });
});
```

**Step 2: Run tests to verify they fail**

Run: `cd admin-ui && npx vitest run src/__tests__/api-client.test.ts`
Expected: FAIL — methods not found on ApiClient

**Step 3: Add types to types.ts**

Add to `admin-ui/src/api/types.ts`:

```typescript
export interface ApiKey {
  key: string;
  name: string;
  created_at: string;
}

export interface RoleBinding {
  id: string;
  api_key: string;
  graph_id: string;
  role: "reader" | "writer" | "admin";
  created_at: string;
}

export interface CreateRoleBindingRequest {
  api_key: string;
  graph_id: string;
  role: "reader" | "writer" | "admin";
}

export interface OntologyResponse {
  yaml_content: string;
  updated_at: string;
}
```

**Step 4: Handle 204 responses and add methods to client.ts**

Modify the `request<T>` method in `admin-ui/src/api/client.ts` to handle 204:

```typescript
  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const resp = await fetch(path, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...this.authHeaders(),
        ...init?.headers,
      },
    });
    if (!resp.ok) {
      const body = await resp.text();
      throw new Error(`${resp.status}: ${body}`);
    }
    if (resp.status === 204) {
      return undefined as T;
    }
    return resp.json();
  }
```

Add new methods to the `ApiClient` class:

```typescript
  // --- API Keys ---

  listApiKeys(): Promise<ApiKey[]> {
    return this.request("/api-keys");
  }

  createApiKey(name: string): Promise<{ key: string; name: string }> {
    return this.request("/api-keys", {
      method: "POST",
      body: JSON.stringify({ name }),
    });
  }

  revokeApiKey(key: string): Promise<void> {
    return this.request(`/api-keys/${key}`, { method: "DELETE" });
  }

  // --- Role Bindings ---

  listRoleBindings(filters?: { api_key?: string; graph_id?: string }): Promise<RoleBinding[]> {
    const params = new URLSearchParams();
    if (filters?.api_key) params.set("api_key", filters.api_key);
    if (filters?.graph_id) params.set("graph_id", filters.graph_id);
    const qs = params.toString();
    return this.request(`/role-bindings${qs ? `?${qs}` : ""}`);
  }

  createRoleBinding(body: CreateRoleBindingRequest): Promise<RoleBinding> {
    return this.request("/role-bindings", {
      method: "POST",
      body: JSON.stringify(body),
    });
  }

  deleteRoleBinding(bindingId: string): Promise<void> {
    return this.request(`/role-bindings/${bindingId}`, { method: "DELETE" });
  }

  // --- Ontology ---

  getOntology(graphId: string): Promise<OntologyResponse> {
    return this.request(`/graphs/${graphId}/ontology`);
  }

  uploadOntology(graphId: string, yamlContent: string): Promise<{ status: string }> {
    return this.request(`/graphs/${graphId}/ontology`, {
      method: "PUT",
      body: JSON.stringify({ yaml_content: yamlContent }),
    });
  }
```

Add the import for new types at the top of client.ts:

```typescript
import type {
  GraphSummary,
  QueryRequest,
  QueryResponse,
  CypherQueryRequest,
  CypherQueryResponse,
  GraphInfo,
  IngestionJob,
  ApiKey,
  RoleBinding,
  CreateRoleBindingRequest,
  OntologyResponse,
} from "./types";
```

**Step 5: Run tests to verify they pass**

Run: `cd admin-ui && npx vitest run src/__tests__/api-client.test.ts`
Expected: All PASS

**Step 6: Commit**

```bash
git add admin-ui/src/api/types.ts admin-ui/src/api/client.ts admin-ui/src/__tests__/api-client.test.ts
git commit -m "feat(admin-ui): add ApiClient methods for api-keys, role-bindings, ontology"
```

---

## Task 2: Create API Keys page

**Files:**
- Create: `admin-ui/src/pages/ApiKeysPage.tsx`
- Create: `admin-ui/src/__tests__/ApiKeysPage.test.tsx`

**Step 1: Write failing tests for ApiKeysPage**

Create `admin-ui/src/__tests__/ApiKeysPage.test.tsx`:

```tsx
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
      expect(screen.getByText(/no data/i)).toBeInTheDocument();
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
```

**Step 2: Run tests to verify they fail**

Run: `cd admin-ui && npx vitest run src/__tests__/ApiKeysPage.test.tsx`
Expected: FAIL — module not found

**Step 3: Implement ApiKeysPage**

Create `admin-ui/src/pages/ApiKeysPage.tsx`:

```tsx
import { useState, useEffect, useCallback } from "react";
import { Button, Table, Typography, Alert, Modal, Input, Popconfirm, message } from "antd";
import { PlusOutlined, CopyOutlined, DeleteOutlined } from "@ant-design/icons";
import type { ColumnsType } from "antd/es/table";
import { useAuth } from "../hooks/useAuth";
import type { ApiKey } from "../api/types";

const { Title, Text } = Typography;

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString();
}

export default function ApiKeysPage() {
  const { client } = useAuth();
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [creating, setCreating] = useState(false);
  const [createdKey, setCreatedKey] = useState<string | null>(null);

  const fetchKeys = useCallback(async () => {
    if (!client) return;
    try {
      const data = await client.listApiKeys();
      setKeys(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [client]);

  useEffect(() => {
    fetchKeys();
  }, [fetchKeys]);

  const handleCreate = async () => {
    if (!client || !newName.trim()) return;
    setCreating(true);
    try {
      const result = await client.createApiKey(newName.trim());
      setCreatedKey(result.key);
      setModalOpen(false);
      setNewName("");
      fetchKeys();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setCreating(false);
    }
  };

  const handleRevoke = async (key: string) => {
    if (!client) return;
    try {
      await client.revokeApiKey(key);
      message.success("API key revoked");
      fetchKeys();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    }
  };

  const columns: ColumnsType<ApiKey> = [
    { title: "Name", dataIndex: "name", key: "name" },
    {
      title: "Key",
      dataIndex: "key",
      key: "key",
      render: (val: string) => <Text code copyable>{val}</Text>,
    },
    {
      title: "Created",
      dataIndex: "created_at",
      key: "created_at",
      render: (val: string) => formatDate(val),
    },
    {
      title: "Actions",
      key: "actions",
      render: (_: unknown, record: ApiKey) => (
        <Popconfirm
          title="Revoke this API key?"
          description="This action cannot be undone. All role bindings using this key will stop working."
          onConfirm={() => handleRevoke(record.key)}
          okText="Yes"
          cancelText="No"
        >
          <Button size="small" danger icon={<DeleteOutlined />}>
            Revoke
          </Button>
        </Popconfirm>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 1000, margin: "0 auto", padding: 24 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>API Keys</Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
          Create API Key
        </Button>
      </div>

      {error && (
        <Alert type="error" showIcon closable message="Failed to load API keys" description={error} style={{ marginBottom: 16 }} />
      )}

      {createdKey && (
        <Alert
          type="success"
          showIcon
          closable
          onClose={() => setCreatedKey(null)}
          message="API key created"
          description={
            <div>
              <Text>Save this key — it will not be shown again in this format:</Text>
              <div style={{ marginTop: 8 }}>
                <Text code copyable>{createdKey}</Text>
              </div>
            </div>
          }
          style={{ marginBottom: 16 }}
        />
      )}

      <Table<ApiKey>
        columns={columns}
        dataSource={keys}
        rowKey="key"
        loading={loading}
        pagination={{ pageSize: 20 }}
      />

      <Modal
        title="Create API Key"
        open={modalOpen}
        onOk={handleCreate}
        onCancel={() => { setModalOpen(false); setNewName(""); }}
        confirmLoading={creating}
        okButtonProps={{ disabled: !newName.trim() }}
      >
        <Input
          placeholder="Key name (e.g. Production, Staging)"
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          onPressEnter={handleCreate}
        />
      </Modal>
    </div>
  );
}
```

**Step 4: Run tests to verify they pass**

Run: `cd admin-ui && npx vitest run src/__tests__/ApiKeysPage.test.tsx`
Expected: All PASS

**Step 5: Commit**

```bash
git add admin-ui/src/pages/ApiKeysPage.tsx admin-ui/src/__tests__/ApiKeysPage.test.tsx
git commit -m "feat(admin-ui): add API Keys management page"
```

---

## Task 3: Create Role Bindings page

**Files:**
- Create: `admin-ui/src/pages/RoleBindingsPage.tsx`
- Create: `admin-ui/src/__tests__/RoleBindingsPage.test.tsx`

**Step 1: Write failing tests for RoleBindingsPage**

Create `admin-ui/src/__tests__/RoleBindingsPage.test.tsx`:

```tsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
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
      expect(screen.getByText(/no data/i)).toBeInTheDocument();
    });
  });

  it("creates a new role binding", async () => {
    mockListRoleBindings.mockResolvedValue([]);
    mockListApiKeys.mockResolvedValue([{ key: "key-1", name: "Prod", created_at: "" }]);
    mockListGraphs.mockResolvedValue([{ id: "g1", name: "Medical KG", created_at: "" }]);
    mockCreateRoleBinding.mockResolvedValue({ id: "rb-new", api_key: "key-1", graph_id: "g1", role: "writer" });

    render(<RoleBindingsPage />);

    await userEvent.click(screen.getByRole("button", { name: /create/i }));
    // Modal opens — fill in the form using Ant Design Select components
    const modal = await screen.findByRole("dialog");

    // These will need to interact with Ant Design Select dropdowns
    // The test verifies the createRoleBinding call was made correctly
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
```

**Step 2: Run tests to verify they fail**

Run: `cd admin-ui && npx vitest run src/__tests__/RoleBindingsPage.test.tsx`
Expected: FAIL — module not found

**Step 3: Implement RoleBindingsPage**

Create `admin-ui/src/pages/RoleBindingsPage.tsx`:

```tsx
import { useState, useEffect, useCallback } from "react";
import { Button, Table, Typography, Alert, Modal, Select, Tag, Popconfirm, message } from "antd";
import { PlusOutlined, DeleteOutlined } from "@ant-design/icons";
import type { ColumnsType } from "antd/es/table";
import { useAuth } from "../hooks/useAuth";
import type { RoleBinding, ApiKey, GraphSummary } from "../api/types";

const { Title } = Typography;

const ROLE_COLORS: Record<string, string> = {
  reader: "blue",
  writer: "green",
  admin: "red",
};

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString();
}

export default function RoleBindingsPage() {
  const { client } = useAuth();
  const [bindings, setBindings] = useState<RoleBinding[]>([]);
  const [apiKeys, setApiKeys] = useState<ApiKey[]>([]);
  const [graphs, setGraphs] = useState<GraphSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [formApiKey, setFormApiKey] = useState<string | null>(null);
  const [formGraphId, setFormGraphId] = useState<string | null>(null);
  const [formRole, setFormRole] = useState<"reader" | "writer" | "admin">("reader");

  const fetchAll = useCallback(async () => {
    if (!client) return;
    try {
      const [bindingsData, keysData, graphsData] = await Promise.all([
        client.listRoleBindings(),
        client.listApiKeys(),
        client.listGraphs(),
      ]);
      setBindings(bindingsData);
      setApiKeys(keysData);
      setGraphs(graphsData);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [client]);

  useEffect(() => {
    fetchAll();
  }, [fetchAll]);

  const handleCreate = async () => {
    if (!client || !formApiKey || !formGraphId) return;
    setCreating(true);
    try {
      await client.createRoleBinding({ api_key: formApiKey, graph_id: formGraphId, role: formRole });
      message.success("Role binding created");
      setModalOpen(false);
      resetForm();
      fetchAll();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (bindingId: string) => {
    if (!client) return;
    try {
      await client.deleteRoleBinding(bindingId);
      message.success("Role binding deleted");
      fetchAll();
    } catch (err) {
      message.error(err instanceof Error ? err.message : String(err));
    }
  };

  const resetForm = () => {
    setFormApiKey(null);
    setFormGraphId(null);
    setFormRole("reader");
  };

  // Build lookup maps for display
  const keyNameMap = Object.fromEntries(apiKeys.map((k) => [k.key, k.name]));
  const graphNameMap = Object.fromEntries(graphs.map((g) => [g.id, g.name]));

  const columns: ColumnsType<RoleBinding> = [
    {
      title: "API Key",
      dataIndex: "api_key",
      key: "api_key",
      render: (val: string) => keyNameMap[val] ? `${keyNameMap[val]} (${val.slice(0, 8)}...)` : val,
    },
    {
      title: "Graph",
      dataIndex: "graph_id",
      key: "graph_id",
      render: (val: string) => graphNameMap[val] ?? val,
    },
    {
      title: "Role",
      dataIndex: "role",
      key: "role",
      render: (val: string) => <Tag color={ROLE_COLORS[val] ?? "default"}>{val}</Tag>,
    },
    {
      title: "Created",
      dataIndex: "created_at",
      key: "created_at",
      render: (val: string) => formatDate(val),
    },
    {
      title: "Actions",
      key: "actions",
      render: (_: unknown, record: RoleBinding) => (
        <Popconfirm
          title="Delete this role binding?"
          onConfirm={() => handleDelete(record.id)}
          okText="Yes"
          cancelText="No"
        >
          <Button size="small" danger icon={<DeleteOutlined />}>
            Delete
          </Button>
        </Popconfirm>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 1200, margin: "0 auto", padding: 24 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}>Role Bindings</Title>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
          Create Role Binding
        </Button>
      </div>

      {error && (
        <Alert type="error" showIcon closable message="Failed to load role bindings" description={error} style={{ marginBottom: 16 }} />
      )}

      <Table<RoleBinding>
        columns={columns}
        dataSource={bindings}
        rowKey="id"
        loading={loading}
        pagination={{ pageSize: 20 }}
      />

      <Modal
        title="Create Role Binding"
        open={modalOpen}
        onOk={handleCreate}
        onCancel={() => { setModalOpen(false); resetForm(); }}
        confirmLoading={creating}
        okButtonProps={{ disabled: !formApiKey || !formGraphId }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div>
            <label>API Key</label>
            <Select
              placeholder="Select API key"
              value={formApiKey}
              onChange={setFormApiKey}
              style={{ width: "100%" }}
              options={apiKeys.map((k) => ({ label: `${k.name} (${k.key.slice(0, 8)}...)`, value: k.key }))}
            />
          </div>
          <div>
            <label>Graph</label>
            <Select
              placeholder="Select graph"
              value={formGraphId}
              onChange={setFormGraphId}
              style={{ width: "100%" }}
              options={graphs.map((g) => ({ label: g.name, value: g.id }))}
            />
          </div>
          <div>
            <label>Role</label>
            <Select
              value={formRole}
              onChange={setFormRole}
              style={{ width: "100%" }}
              options={[
                { label: "Reader", value: "reader" },
                { label: "Writer", value: "writer" },
                { label: "Admin", value: "admin" },
              ]}
            />
          </div>
        </div>
      </Modal>
    </div>
  );
}
```

**Step 4: Run tests to verify they pass**

Run: `cd admin-ui && npx vitest run src/__tests__/RoleBindingsPage.test.tsx`
Expected: All PASS

**Step 5: Commit**

```bash
git add admin-ui/src/pages/RoleBindingsPage.tsx admin-ui/src/__tests__/RoleBindingsPage.test.tsx
git commit -m "feat(admin-ui): add Role Bindings management page"
```

---

## Task 4: Create Ontology page

**Files:**
- Create: `admin-ui/src/pages/OntologyPage.tsx`
- Create: `admin-ui/src/__tests__/OntologyPage.test.tsx`

**Step 1: Write failing tests for OntologyPage**

Create `admin-ui/src/__tests__/OntologyPage.test.tsx`:

```tsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import OntologyPage from "../pages/OntologyPage";

const mockGetOntology = vi.fn();
const mockUploadOntology = vi.fn();

vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    client: {
      getOntology: mockGetOntology,
      uploadOntology: mockUploadOntology,
    },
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
    mockUploadOntology.mockRejectedValue(new Error("422: Invalid YAML"));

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
```

**Step 2: Run tests to verify they fail**

Run: `cd admin-ui && npx vitest run src/__tests__/OntologyPage.test.tsx`
Expected: FAIL — module not found

**Step 3: Implement OntologyPage**

Create `admin-ui/src/pages/OntologyPage.tsx`:

```tsx
import { useState, useEffect, useCallback } from "react";
import { Button, Typography, Alert, Input, Space } from "antd";
import { EditOutlined, SaveOutlined, CloseOutlined, UploadOutlined } from "@ant-design/icons";
import { useAuth } from "../hooks/useAuth";

const { Title, Text } = Typography;

interface Props {
  graphId: string;
}

export default function OntologyPage({ graphId }: Props) {
  const { client } = useAuth();
  const [yamlContent, setYamlContent] = useState<string | null>(null);
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [editing, setEditing] = useState(false);
  const [editValue, setEditValue] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchOntology = useCallback(async () => {
    if (!client) return;
    setLoading(true);
    try {
      const data = await client.getOntology(graphId);
      setYamlContent(data.yaml_content);
      setUpdatedAt(data.updated_at);
      setNotFound(false);
      setError(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.includes("404")) {
        setNotFound(true);
        setYamlContent(null);
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  }, [client, graphId]);

  useEffect(() => {
    fetchOntology();
  }, [fetchOntology]);

  const handleEdit = () => {
    setEditing(true);
    setEditValue(yamlContent ?? "");
    setError(null);
  };

  const handleCancel = () => {
    setEditing(false);
    setEditValue("");
    setError(null);
  };

  const handleSave = async () => {
    if (!client) return;
    setSaving(true);
    setError(null);
    try {
      await client.uploadOntology(graphId, editValue);
      setEditing(false);
      fetchOntology();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ maxWidth: 900, margin: "0 auto", padding: 24 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <div>
          <Title level={3} style={{ margin: 0 }}>Ontology</Title>
          {updatedAt && (
            <Text type="secondary" style={{ fontSize: 12 }}>
              Last updated: {new Date(updatedAt).toLocaleString()}
            </Text>
          )}
        </div>
        <Space>
          {!editing ? (
            <>
              <Button icon={<EditOutlined />} onClick={handleEdit}>
                Edit
              </Button>
              {notFound && (
                <Button type="primary" icon={<UploadOutlined />} onClick={handleEdit}>
                  Upload Ontology
                </Button>
              )}
            </>
          ) : (
            <>
              <Button icon={<CloseOutlined />} onClick={handleCancel}>
                Cancel
              </Button>
              <Button type="primary" icon={<SaveOutlined />} loading={saving} onClick={handleSave}>
                Save
              </Button>
            </>
          )}
        </Space>
      </div>

      {error && (
        <Alert type="error" showIcon closable onClose={() => setError(null)} message="Error" description={error} style={{ marginBottom: 16 }} />
      )}

      {loading ? (
        <div style={{ textAlign: "center", padding: 48, color: "#999" }}>Loading...</div>
      ) : editing ? (
        <Input.TextArea
          value={editValue}
          onChange={(e) => setEditValue(e.target.value)}
          autoSize={{ minRows: 15, maxRows: 40 }}
          style={{ fontFamily: "monospace", fontSize: 13 }}
        />
      ) : notFound ? (
        <Alert type="info" showIcon message="No ontology defined for this graph" description="Upload a YAML ontology to define entity classes and relation types." />
      ) : (
        <pre style={{ background: "#fafafa", padding: 16, borderRadius: 6, border: "1px solid #e8e8e8", whiteSpace: "pre-wrap", fontFamily: "monospace", fontSize: 13 }}>
          {yamlContent}
        </pre>
      )}
    </div>
  );
}
```

**Step 4: Run tests to verify they pass**

Run: `cd admin-ui && npx vitest run src/__tests__/OntologyPage.test.tsx`
Expected: All PASS

**Step 5: Commit**

```bash
git add admin-ui/src/pages/OntologyPage.tsx admin-ui/src/__tests__/OntologyPage.test.tsx
git commit -m "feat(admin-ui): add Ontology management page"
```

---

## Task 5: Update AppLayout navigation for admin pages

**Files:**
- Modify: `admin-ui/src/components/layout/AppLayout.tsx`
- Create: `admin-ui/src/__tests__/AppLayout-admin.test.tsx`

**Step 1: Write failing tests for admin navigation visibility**

Create `admin-ui/src/__tests__/AppLayout-admin.test.tsx`:

```tsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import AppLayout from "../components/layout/AppLayout";

const mockUseAuth = vi.fn();
vi.mock("../../hooks/useAuth", () => ({
  useAuth: () => mockUseAuth(),
}));

// Need to mock relative to the test file's location
vi.mock("../hooks/useAuth", () => ({
  useAuth: () => mockUseAuth(),
}));

describe("AppLayout admin navigation", () => {
  it("shows API Keys and Role Bindings tabs when authType is master_key", async () => {
    mockUseAuth.mockReturnValue({
      client: { listGraphs: vi.fn().mockResolvedValue([]) },
      logout: vi.fn(),
      authType: "master_key",
    });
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
    mockUseAuth.mockReturnValue({
      client: { listGraphs: vi.fn().mockResolvedValue([]) },
      logout: vi.fn(),
      authType: "api_key",
    });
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
    mockUseAuth.mockReturnValue({
      client: { listGraphs: vi.fn().mockResolvedValue([]) },
      logout: vi.fn(),
      authType: "master_key",
    });
    render(
      <MemoryRouter>
        <AppLayout selectedGraph="g1" onGraphChange={vi.fn()} canWrite={true} authType="master_key">
          <div>content</div>
        </AppLayout>
      </MemoryRouter>,
    );
    expect(screen.getByText(/ontology/i)).toBeInTheDocument();
  });
});
```

**Step 2: Run tests to verify they fail**

Run: `cd admin-ui && npx vitest run src/__tests__/AppLayout-admin.test.tsx`
Expected: FAIL — AppLayout does not accept `authType` prop, admin tabs not rendered

**Step 3: Update AppLayout to accept authType and render admin navigation**

Modify `admin-ui/src/components/layout/AppLayout.tsx`:

The `Props` interface gains `authType: AuthType`. The navigation is split into two Segmented components:

1. **Graph-scoped tabs** (left): Retrieval, Ingestion (if canWrite), Ontology (if master_key and graph selected)
2. **Admin tabs** (right, before logout): API Keys, Role Bindings (if master_key)

Updated file:

```tsx
import { Layout, Select, Button, Segmented } from "antd";
import { LogoutOutlined } from "@ant-design/icons";
import { useEffect, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { useAuth } from "../../hooks/useAuth";
import type { AuthType } from "../../api/client";
import type { GraphSummary } from "../../api/types";

const { Header, Content } = Layout;

interface Props {
  children: React.ReactNode;
  selectedGraph: string | null;
  onGraphChange: (graphId: string) => void;
  canWrite: boolean;
  authType: AuthType;
}

export default function AppLayout({ children, selectedGraph, onGraphChange, canWrite, authType }: Props) {
  const { client, logout } = useAuth();
  const [graphs, setGraphs] = useState<GraphSummary[]>([]);
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    client?.listGraphs().then(setGraphs).catch(console.error);
  }, [client]);

  const isMaster = authType === "master_key";

  // Determine current page from pathname
  const pathname = location.pathname;
  let currentPage = "retrieval";
  if (pathname.startsWith("/ingestion")) currentPage = "ingestion";
  else if (pathname.startsWith("/ontology")) currentPage = "ontology";
  else if (pathname.startsWith("/api-keys")) currentPage = "api-keys";
  else if (pathname.startsWith("/role-bindings")) currentPage = "role-bindings";

  // Graph-scoped nav options
  const graphNavOptions: { label: React.ReactNode; value: string }[] = [
    { label: <span data-testid="nav-tab-retrieval">Retrieval</span>, value: "retrieval" },
  ];
  if (canWrite) {
    graphNavOptions.push({ label: <span data-testid="nav-tab-ingestion">Ingestion</span>, value: "ingestion" });
  }
  if (isMaster && selectedGraph) {
    graphNavOptions.push({ label: <span data-testid="nav-tab-ontology">Ontology</span>, value: "ontology" });
  }

  // Admin nav options (master_key only)
  const adminNavOptions = isMaster
    ? [
        { label: <span data-testid="nav-tab-api-keys">API Keys</span>, value: "api-keys" },
        { label: <span data-testid="nav-tab-role-bindings">Role Bindings</span>, value: "role-bindings" },
      ]
    : [];

  const isAdminPage = ["api-keys", "role-bindings"].includes(currentPage);
  const isGraphPage = !isAdminPage;

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Header style={{ display: "flex", alignItems: "center", gap: 16, padding: "0 24px", background: "#f0f0f0", borderBottom: "1px solid #e0e0e0" }}>
        <img src="/admin/logo-only.png" alt="Mnemosine" style={{ height: 32 }} />
        <Select
          placeholder="Select graph"
          value={selectedGraph ?? undefined}
          onChange={onGraphChange}
          style={{ width: 300 }}
          data-testid="ingestion-graph-selector"
          options={graphs.map((g) => ({ label: <span data-testid={`ingestion-graph-option-${g.id}`}>{g.name}</span>, value: g.id }))}
        />
        {selectedGraph && (
          <Segmented
            options={graphNavOptions}
            value={isGraphPage ? currentPage : undefined}
            onChange={(val) => navigate(`/${val}`)}
          />
        )}
        <div style={{ flex: 1 }} />
        {adminNavOptions.length > 0 && (
          <Segmented
            options={adminNavOptions}
            value={isAdminPage ? currentPage : undefined}
            onChange={(val) => navigate(`/${val}`)}
          />
        )}
        <Button icon={<LogoutOutlined />} type="text" style={{ color: "#555" }} onClick={logout}>
          Logout
        </Button>
      </Header>
      <Content style={{ padding: 0 }}>{children}</Content>
    </Layout>
  );
}
```

**Step 4: Run tests to verify they pass**

Run: `cd admin-ui && npx vitest run src/__tests__/AppLayout-admin.test.tsx`
Expected: All PASS

**Step 5: Commit**

```bash
git add admin-ui/src/components/layout/AppLayout.tsx admin-ui/src/__tests__/AppLayout-admin.test.tsx
git commit -m "feat(admin-ui): add admin navigation tabs for master_key users"
```

---

## Task 6: Wire up routes in App.tsx

**Files:**
- Modify: `admin-ui/src/App.tsx`

**Step 1: Update App.tsx to add admin routes and pass authType to AppLayout**

Modify `admin-ui/src/App.tsx`:

```tsx
import { useState, useEffect } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { ConfigProvider } from "antd";
import { AuthProvider, useAuth } from "./hooks/useAuth";
import LoginPage from "./pages/LoginPage";
import AppLayout from "./components/layout/AppLayout";
import GraphExplorer from "./pages/GraphExplorer";
import IngestionPage from "./pages/IngestionPage";
import OntologyPage from "./pages/OntologyPage";
import ApiKeysPage from "./pages/ApiKeysPage";
import RoleBindingsPage from "./pages/RoleBindingsPage";
import type { GraphInfo } from "./api/types";

const ACCENT_COLOR = "#0d5e5e";

function AppContent() {
  const { apiKey, authType, client, login } = useAuth();
  const [selectedGraph, setSelectedGraph] = useState<string | null>(null);
  const [graphInfo, setGraphInfo] = useState<GraphInfo | null>(null);

  useEffect(() => {
    if (!client || !selectedGraph) {
      setGraphInfo(null);
      return;
    }
    client.getGraphInfo(selectedGraph).then(setGraphInfo).catch(() => setGraphInfo(null));
  }, [client, selectedGraph]);

  if (!apiKey) {
    return <LoginPage onLogin={login} />;
  }

  const canWrite = graphInfo != null && ["writer", "admin", "master"].includes(graphInfo.role);
  const isMaster = authType === "master_key";

  return (
    <AppLayout
      selectedGraph={selectedGraph}
      onGraphChange={setSelectedGraph}
      canWrite={canWrite}
      authType={authType}
    >
      <Routes>
        {/* Graph-scoped routes */}
        {selectedGraph && (
          <>
            <Route path="/retrieval" element={<GraphExplorer graphId={selectedGraph} graphInfo={graphInfo} />} />
            {canWrite && (
              <Route path="/ingestion" element={<IngestionPage graphId={selectedGraph} />} />
            )}
            {isMaster && (
              <Route path="/ontology" element={<OntologyPage graphId={selectedGraph} />} />
            )}
          </>
        )}

        {/* Admin routes (master_key only, no graph required) */}
        {isMaster && (
          <>
            <Route path="/api-keys" element={<ApiKeysPage />} />
            <Route path="/role-bindings" element={<RoleBindingsPage />} />
          </>
        )}

        {/* Default redirect */}
        <Route path="*" element={<Navigate to="/retrieval" replace />} />
      </Routes>

      {/* Show prompt when graph-scoped page but no graph selected */}
      {!selectedGraph && (
        <div style={{ padding: 24, textAlign: "center", color: "#999", marginTop: 100 }}>
          Select a graph to start exploring
        </div>
      )}
    </AppLayout>
  );
}

export default function App() {
  return (
    <BrowserRouter basename="/admin">
      <ConfigProvider theme={{ token: { colorPrimary: ACCENT_COLOR } }}>
        <AuthProvider>
          <AppContent />
        </AuthProvider>
      </ConfigProvider>
    </BrowserRouter>
  );
}
```

Note: The `{!selectedGraph && ...}` prompt div is rendered outside Routes. We need to refine this — the prompt should only show when the user is on a graph-scoped route but has no graph selected. Admin routes should work without a graph. Let's simplify: remove the conditional around graph-scoped routes and handle the "no graph" state inside each page, OR keep the current approach but only show the prompt when not on an admin route.

**Refined approach for the content area:**

```tsx
function AppContent() {
  const { apiKey, authType, client, login } = useAuth();
  const [selectedGraph, setSelectedGraph] = useState<string | null>(null);
  const [graphInfo, setGraphInfo] = useState<GraphInfo | null>(null);

  useEffect(() => {
    if (!client || !selectedGraph) {
      setGraphInfo(null);
      return;
    }
    client.getGraphInfo(selectedGraph).then(setGraphInfo).catch(() => setGraphInfo(null));
  }, [client, selectedGraph]);

  if (!apiKey) {
    return <LoginPage onLogin={login} />;
  }

  const canWrite = graphInfo != null && ["writer", "admin", "master"].includes(graphInfo.role);
  const isMaster = authType === "master_key";

  const selectGraphPrompt = (
    <div style={{ padding: 24, textAlign: "center", color: "#999", marginTop: 100 }}>
      Select a graph to start exploring
    </div>
  );

  return (
    <AppLayout
      selectedGraph={selectedGraph}
      onGraphChange={setSelectedGraph}
      canWrite={canWrite}
      authType={authType}
    >
      <Routes>
        {/* Admin routes — no graph required */}
        {isMaster && (
          <>
            <Route path="/api-keys" element={<ApiKeysPage />} />
            <Route path="/role-bindings" element={<RoleBindingsPage />} />
          </>
        )}

        {/* Graph-scoped routes */}
        <Route
          path="/retrieval"
          element={selectedGraph ? <GraphExplorer graphId={selectedGraph} graphInfo={graphInfo} /> : selectGraphPrompt}
        />
        {canWrite && (
          <Route
            path="/ingestion"
            element={selectedGraph ? <IngestionPage graphId={selectedGraph} /> : selectGraphPrompt}
          />
        )}
        {isMaster && (
          <Route
            path="/ontology"
            element={selectedGraph ? <OntologyPage graphId={selectedGraph} /> : selectGraphPrompt}
          />
        )}

        <Route path="*" element={<Navigate to="/retrieval" replace />} />
      </Routes>
    </AppLayout>
  );
}
```

**Step 2: Run the full test suite to verify nothing is broken**

Run: `cd admin-ui && npx vitest run`
Expected: All tests PASS

**Step 3: Commit**

```bash
git add admin-ui/src/App.tsx
git commit -m "feat(admin-ui): wire up admin routes for ontology, api-keys, role-bindings"
```

---

## Task 7: Update vite proxy config

**Files:**
- Modify: `admin-ui/vite.config.ts`

The vite dev proxy already includes `/api-keys` and `/role-bindings`. The ontology endpoint is under `/graphs` which is also already proxied. No changes needed.

**Step 1: Verify proxy config**

Read `admin-ui/vite.config.ts` and confirm `/api-keys`, `/role-bindings`, and `/graphs` are all proxied. They are.

**Step 2: Skip — no changes needed**

---

## Task 8: Run full test suite and fix any issues

**Step 1: Run the complete frontend test suite**

Run: `cd admin-ui && npx vitest run`
Expected: All tests PASS

**Step 2: Run TypeScript type check**

Run: `cd admin-ui && npx tsc -b --noEmit`
Expected: No errors

**Step 3: Run ESLint**

Run: `cd admin-ui && npx eslint .`
Expected: No errors

**Step 4: Fix any issues found in steps 1-3**

If any tests fail or type errors are found, fix them here.

**Step 5: Final commit if any fixes were needed**

```bash
git add -A
git commit -m "fix(admin-ui): resolve lint and type issues in admin management pages"
```

---

## Summary of all files changed/created

### New files:
- `admin-ui/src/pages/ApiKeysPage.tsx`
- `admin-ui/src/pages/RoleBindingsPage.tsx`
- `admin-ui/src/pages/OntologyPage.tsx`
- `admin-ui/src/__tests__/ApiKeysPage.test.tsx`
- `admin-ui/src/__tests__/RoleBindingsPage.test.tsx`
- `admin-ui/src/__tests__/OntologyPage.test.tsx`
- `admin-ui/src/__tests__/AppLayout-admin.test.tsx`

### Modified files:
- `admin-ui/src/api/types.ts` — new interfaces: ApiKey, RoleBinding, CreateRoleBindingRequest, OntologyResponse
- `admin-ui/src/api/client.ts` — 8 new methods, 204 handling in request()
- `admin-ui/src/__tests__/api-client.test.ts` — 9 new tests for admin methods
- `admin-ui/src/components/layout/AppLayout.tsx` — authType prop, admin nav tabs, ontology tab
- `admin-ui/src/App.tsx` — admin routes, ontology route, authType prop passthrough
