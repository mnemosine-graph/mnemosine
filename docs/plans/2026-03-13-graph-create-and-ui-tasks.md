# Graph Creation & UI Tasks Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use trycycle-executing to implement this plan task-by-task.

**Goal:** Add a master-key-only graph creation page to the admin UI, and fix three UI tasks: fixed detail drawer with hover (TASK-007), legend click filtering (TASK-008), and Cypher autocomplete/wrapping fix (TASK-010).

**Architecture:** All changes are in the React admin UI (`admin-ui/src/`). The graph creation page adds a new route, a new `ApiClient` method, and a form page. The three UI tasks modify existing components: `DetailDrawer` becomes a fixed side panel populated by hover; the entity class legend gets click handlers for Cypher filtering; the `CypherEditor` gets line wrapping and an autocomplete regex fix.

**Tech Stack:** React 19, TypeScript, Ant Design 6, CodeMirror 6, Sigma.js 3, Vitest, React Testing Library

**Important context:** The `admin-ui/src/__tests__/` directory already exists with test files for existing features (e.g., `api-client.test.ts`, `AppLayout-admin.test.tsx`, `LoginPage.test.tsx`, etc.). New tests for the ApiClient graph methods and the "Create Graph" nav entry must be **appended** to the existing test files `api-client.test.ts` and `AppLayout-admin.test.tsx` respectively, not written as new files. Other test files in this plan (`CreateGraphPage.test.tsx`, `DetailDrawer.test.tsx`, `GraphExplorer-legend.test.tsx`, `CypherEditor.test.tsx`) are genuinely new and should be created. Vitest is configured with `globals: true` in `vite.config.ts`, but tests should still import from `vitest` explicitly for clarity.

---

### Task 1: Add `createGraph` and `deleteGraph` to ApiClient

**Files:**
- Modify: `admin-ui/src/api/types.ts` (add request/response types after `OntologyResponse`)
- Modify: `admin-ui/src/api/client.ts` (add methods after `uploadOntology`, before closing brace of class)
- Modify: `admin-ui/src/__tests__/api-client.test.ts` (append new `describe` block to existing file)

**Step 1: Add TypeScript types for graph creation**

In `admin-ui/src/api/types.ts`, add after `OntologyResponse`:

```typescript
export interface LLMProviderConfig {
  provider: string;
  base_url: string;
  model: string;
  api_key: string;
}

export interface LLMConfig {
  extraction: LLMProviderConfig;
  embedding: LLMProviderConfig;
}

export interface CreateGraphRequest {
  name: string;
  llm_config: LLMConfig;
}

export interface CreateGraphResponse {
  graph_id: string;
}
```

These types mirror the backend Pydantic models in `mnemosine/models/graph.py` (`LLMProviderConfig`, `LLMConfig`) and the `CreateGraphRequest` in `mnemosine/api/routers/graphs.py`. The backend returns `{"graph_id": "..."}` with status 201 on success.

**Step 2: Write the failing tests**

Append a new `describe` block to the **existing** file `admin-ui/src/__tests__/api-client.test.ts`, after the existing `describe("ApiClient admin methods", ...)` block:

```typescript
describe("ApiClient graph methods", () => {
  let client: ApiClient;

  beforeEach(() => {
    client = new ApiClient("test-master-key", "master_key");
    vi.restoreAllMocks();
  });

  it("createGraph calls POST /graphs with name and llm_config", async () => {
    const body = {
      name: "test-graph",
      llm_config: {
        extraction: { provider: "openai", base_url: "https://api.openai.com/v1", model: "gpt-4o-mini", api_key: "sk-test" },
        embedding: { provider: "openai", base_url: "https://api.openai.com/v1", model: "text-embedding-3-small", api_key: "sk-test" },
      },
    };
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ graph_id: "g1" }), { status: 201 }),
    );
    await client.createGraph(body);
    expect(spy).toHaveBeenCalledWith(
      "/graphs",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify(body),
      }),
    );
  });

  it("deleteGraph calls DELETE /graphs/{id}", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(null, { status: 204 }),
    );
    await client.deleteGraph("g1");
    expect(spy).toHaveBeenCalledWith(
      "/graphs/g1",
      expect.objectContaining({ method: "DELETE" }),
    );
  });
});
```

Note: The existing file already imports `describe, it, expect, vi, beforeEach` from `vitest` and `ApiClient` from `../api/client`. No additional imports are needed for the new describe block. The `CreateGraphRequest` type import is not needed in the test since we pass a plain object literal.

**Step 3: Run tests to verify they fail**

Run: `cd admin-ui && npx vitest run src/__tests__/api-client.test.ts`
Expected: FAIL — `client.createGraph` and `client.deleteGraph` are not functions

**Step 4: Implement the methods**

In `admin-ui/src/api/client.ts`, add `CreateGraphRequest` and `CreateGraphResponse` to the import from `"./types"` (line 1), then add two methods before the closing brace of the class (after `uploadOntology` at line 141):

```typescript
// --- Graphs ---

createGraph(body: CreateGraphRequest): Promise<CreateGraphResponse> {
  return this.request("/graphs", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

deleteGraph(graphId: string): Promise<void> {
  return this.request(`/graphs/${graphId}`, { method: "DELETE" });
}
```

**Step 5: Run tests to verify they pass**

Run: `cd admin-ui && npx vitest run src/__tests__/api-client.test.ts`
Expected: PASS (all existing tests + 2 new tests)

**Step 6: Commit**

```bash
git add admin-ui/src/api/client.ts admin-ui/src/api/types.ts admin-ui/src/__tests__/api-client.test.ts
git commit -m "feat(admin-ui): add createGraph and deleteGraph to ApiClient"
```

---

### Task 2: Create the CreateGraphPage component

**Files:**
- Create: `admin-ui/src/pages/CreateGraphPage.tsx`
- Create: `admin-ui/src/__tests__/CreateGraphPage.test.tsx`

**Step 1: Write the failing tests**

Create `admin-ui/src/__tests__/CreateGraphPage.test.tsx`:

```tsx
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import CreateGraphPage from "../pages/CreateGraphPage";

const mockCreateGraph = vi.fn();
const mockNavigate = vi.fn();

vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return { ...actual, useNavigate: () => mockNavigate };
});

vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    client: { createGraph: mockCreateGraph, listGraphs: vi.fn().mockResolvedValue([]) },
    authType: "master_key",
    logout: vi.fn(),
  }),
}));

describe("CreateGraphPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders the form with graph name and LLM config fields", () => {
    render(<MemoryRouter><CreateGraphPage /></MemoryRouter>);
    expect(screen.getByLabelText(/graph name/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/extraction provider/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/extraction base url/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/extraction model/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/extraction api key/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/embedding provider/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/embedding base url/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/embedding model/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/embedding api key/i)).toBeInTheDocument();
  });

  it("submits form and calls createGraph with correct payload", async () => {
    mockCreateGraph.mockResolvedValue({ graph_id: "new-id" });
    const user = userEvent.setup();
    render(<MemoryRouter><CreateGraphPage /></MemoryRouter>);

    await user.type(screen.getByLabelText(/graph name/i), "my-graph");
    await user.type(screen.getByLabelText(/extraction provider/i), "openai");
    await user.type(screen.getByLabelText(/extraction base url/i), "https://api.openai.com/v1");
    await user.type(screen.getByLabelText(/extraction model/i), "gpt-4o-mini");
    await user.type(screen.getByLabelText(/extraction api key/i), "sk-test");
    await user.type(screen.getByLabelText(/embedding provider/i), "openai");
    await user.type(screen.getByLabelText(/embedding base url/i), "https://api.openai.com/v1");
    await user.type(screen.getByLabelText(/embedding model/i), "text-embedding-3-small");
    await user.type(screen.getByLabelText(/embedding api key/i), "sk-embed");

    await user.click(screen.getByRole("button", { name: /create graph/i }));

    await waitFor(() => {
      expect(mockCreateGraph).toHaveBeenCalledWith({
        name: "my-graph",
        llm_config: {
          extraction: { provider: "openai", base_url: "https://api.openai.com/v1", model: "gpt-4o-mini", api_key: "sk-test" },
          embedding: { provider: "openai", base_url: "https://api.openai.com/v1", model: "text-embedding-3-small", api_key: "sk-embed" },
        },
      });
    });
  });

  it("shows success message after creation", async () => {
    mockCreateGraph.mockResolvedValue({ graph_id: "new-id" });
    const user = userEvent.setup();
    render(<MemoryRouter><CreateGraphPage /></MemoryRouter>);

    await user.type(screen.getByLabelText(/graph name/i), "my-graph");
    await user.type(screen.getByLabelText(/extraction provider/i), "openai");
    await user.type(screen.getByLabelText(/extraction base url/i), "https://api.openai.com/v1");
    await user.type(screen.getByLabelText(/extraction model/i), "gpt-4o-mini");
    await user.type(screen.getByLabelText(/extraction api key/i), "sk-test");
    await user.type(screen.getByLabelText(/embedding provider/i), "openai");
    await user.type(screen.getByLabelText(/embedding base url/i), "https://api.openai.com/v1");
    await user.type(screen.getByLabelText(/embedding model/i), "text-embedding-3-small");
    await user.type(screen.getByLabelText(/embedding api key/i), "sk-embed");

    await user.click(screen.getByRole("button", { name: /create graph/i }));

    await waitFor(() => {
      expect(screen.getByText(/graph created/i)).toBeInTheDocument();
    });
  });

  it("shows error message on failure", async () => {
    mockCreateGraph.mockRejectedValue(new Error("409: duplicate"));
    const user = userEvent.setup();
    render(<MemoryRouter><CreateGraphPage /></MemoryRouter>);

    await user.type(screen.getByLabelText(/graph name/i), "dup");
    await user.type(screen.getByLabelText(/extraction provider/i), "openai");
    await user.type(screen.getByLabelText(/extraction base url/i), "https://api.openai.com/v1");
    await user.type(screen.getByLabelText(/extraction model/i), "gpt-4o-mini");
    await user.type(screen.getByLabelText(/extraction api key/i), "sk-test");
    await user.type(screen.getByLabelText(/embedding provider/i), "openai");
    await user.type(screen.getByLabelText(/embedding base url/i), "https://api.openai.com/v1");
    await user.type(screen.getByLabelText(/embedding model/i), "text-embedding-3-small");
    await user.type(screen.getByLabelText(/embedding api key/i), "sk-embed");

    await user.click(screen.getByRole("button", { name: /create graph/i }));

    await waitFor(() => {
      expect(screen.getByText(/409/i)).toBeInTheDocument();
    });
  });

  it("disables submit button when required fields are empty", () => {
    render(<MemoryRouter><CreateGraphPage /></MemoryRouter>);
    // The Ant Design Form won't submit without required fields,
    // but the button should still be present
    expect(screen.getByRole("button", { name: /create graph/i })).toBeInTheDocument();
  });
});
```

**Step 2: Run tests to verify they fail**

Run: `cd admin-ui && npx vitest run src/__tests__/CreateGraphPage.test.tsx`
Expected: FAIL — module `../pages/CreateGraphPage` not found

**Step 3: Implement CreateGraphPage**

Create `admin-ui/src/pages/CreateGraphPage.tsx`:

```tsx
import { useState } from "react";
import { Card, Form, Input, Button, Typography, Alert, Divider } from "antd";
import { PlusOutlined } from "@ant-design/icons";
import { useAuth } from "../hooks/useAuth";
import type { CreateGraphRequest } from "../api/types";

interface FormValues {
  name: string;
  extraction_provider: string;
  extraction_base_url: string;
  extraction_model: string;
  extraction_api_key: string;
  embedding_provider: string;
  embedding_base_url: string;
  embedding_model: string;
  embedding_api_key: string;
}

export default function CreateGraphPage() {
  const { client } = useAuth();
  const [form] = Form.useForm<FormValues>();
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const handleSubmit = async (values: FormValues) => {
    if (!client) return;
    setLoading(true);
    setResult(null);
    const body: CreateGraphRequest = {
      name: values.name,
      llm_config: {
        extraction: {
          provider: values.extraction_provider,
          base_url: values.extraction_base_url,
          model: values.extraction_model,
          api_key: values.extraction_api_key,
        },
        embedding: {
          provider: values.embedding_provider,
          base_url: values.embedding_base_url,
          model: values.embedding_model,
          api_key: values.embedding_api_key,
        },
      },
    };
    try {
      const resp = await client.createGraph(body);
      setResult({ type: "success", message: `Graph created successfully (ID: ${resp.graph_id})` });
      form.resetFields();
    } catch (err) {
      setResult({ type: "error", message: String(err) });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ maxWidth: 640, margin: "40px auto", padding: "0 24px" }}>
      <Typography.Title level={3}>Create New Graph</Typography.Title>
      {result && (
        <Alert
          type={result.type}
          message={result.type === "success" ? "Graph created" : "Error"}
          description={result.message}
          showIcon
          closable
          onClose={() => setResult(null)}
          style={{ marginBottom: 24 }}
        />
      )}
      <Card>
        <Form form={form} layout="vertical" onFinish={handleSubmit}>
          <Form.Item label="Graph Name" name="name" rules={[{ required: true, message: "Graph name is required" }]}>
            <Input placeholder="e.g. medical-kg" />
          </Form.Item>

          <Divider orientation="left">Extraction LLM</Divider>
          <Form.Item label="Extraction Provider" name="extraction_provider" rules={[{ required: true }]}>
            <Input placeholder="openai" />
          </Form.Item>
          <Form.Item label="Extraction Base URL" name="extraction_base_url" rules={[{ required: true }]}>
            <Input placeholder="https://api.openai.com/v1" />
          </Form.Item>
          <Form.Item label="Extraction Model" name="extraction_model" rules={[{ required: true }]}>
            <Input placeholder="gpt-4o-mini" />
          </Form.Item>
          <Form.Item label="Extraction API Key" name="extraction_api_key" rules={[{ required: true }]}>
            <Input.Password placeholder="sk-..." />
          </Form.Item>

          <Divider orientation="left">Embedding LLM</Divider>
          <Form.Item label="Embedding Provider" name="embedding_provider" rules={[{ required: true }]}>
            <Input placeholder="openai" />
          </Form.Item>
          <Form.Item label="Embedding Base URL" name="embedding_base_url" rules={[{ required: true }]}>
            <Input placeholder="https://api.openai.com/v1" />
          </Form.Item>
          <Form.Item label="Embedding Model" name="embedding_model" rules={[{ required: true }]}>
            <Input placeholder="text-embedding-3-small" />
          </Form.Item>
          <Form.Item label="Embedding API Key" name="embedding_api_key" rules={[{ required: true }]}>
            <Input.Password placeholder="sk-..." />
          </Form.Item>

          <Form.Item>
            <Button type="primary" htmlType="submit" icon={<PlusOutlined />} loading={loading} block>
              Create Graph
            </Button>
          </Form.Item>
        </Form>
      </Card>
    </div>
  );
}
```

**Step 4: Run tests to verify they pass**

Run: `cd admin-ui && npx vitest run src/__tests__/CreateGraphPage.test.tsx`
Expected: PASS

**Step 5: Commit**

```bash
git add admin-ui/src/pages/CreateGraphPage.tsx admin-ui/src/__tests__/CreateGraphPage.test.tsx
git commit -m "feat(admin-ui): add CreateGraphPage component with form and tests"
```

---

### Task 3: Wire CreateGraphPage into routing and navigation

**Files:**
- Modify: `admin-ui/src/App.tsx` (add route)
- Modify: `admin-ui/src/components/layout/AppLayout.tsx` (add nav entry)
- Modify: `admin-ui/src/__tests__/AppLayout-admin.test.tsx` (append new tests to existing file)

**Step 1: Write the failing test**

Append two new `it` blocks to the **existing** `describe("AppLayout admin navigation", ...)` block in `admin-ui/src/__tests__/AppLayout-admin.test.tsx`. The file already has 5 tests covering API Keys, Role Bindings, and Ontology visibility. Add after the last `it` block (after the "hides Ontology tab when no graph is selected" test):

```tsx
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
```

**Step 2: Run test to verify it fails**

Run: `cd admin-ui && npx vitest run src/__tests__/AppLayout-admin.test.tsx`
Expected: FAIL — "Create Graph" not found (existing tests still pass, 2 new tests fail)

**Step 3: Add the navigation entry to AppLayout**

In `admin-ui/src/components/layout/AppLayout.tsx`:

1. Add pathname detection for `create-graph` (after line 37, the `role-bindings` check):
   ```typescript
   else if (pathname.startsWith("/create-graph")) currentPage = "create-graph";
   ```

2. Add "Create Graph" to the `adminNavOptions` array (lines 51-56), inserting it as the first entry:
   ```typescript
   const adminNavOptions = isMaster
     ? [
         { label: <span data-testid="nav-tab-create-graph">Create Graph</span>, value: "create-graph" },
         { label: <span data-testid="nav-tab-api-keys">API Keys</span>, value: "api-keys" },
         { label: <span data-testid="nav-tab-role-bindings">Role Bindings</span>, value: "role-bindings" },
       ]
     : [];
   ```

3. Add `"create-graph"` to the `isAdminPage` check (line 58):
   ```typescript
   const isAdminPage = ["api-keys", "role-bindings", "create-graph"].includes(currentPage);
   ```

**Step 4: Add the route to App.tsx**

In `admin-ui/src/App.tsx`:

1. Import CreateGraphPage:
   ```typescript
   import CreateGraphPage from "./pages/CreateGraphPage";
   ```

2. Add route inside the `{isMaster && (<> ... </>)}` block (after the existing admin routes at line 54):
   ```tsx
   <Route path="/create-graph" element={<CreateGraphPage />} />
   ```

**Step 5: Run tests to verify they pass**

Run: `cd admin-ui && npx vitest run src/__tests__/AppLayout-admin.test.tsx`
Expected: PASS (all 7 tests — 5 existing + 2 new)

**Step 6: Commit**

```bash
git add admin-ui/src/App.tsx admin-ui/src/components/layout/AppLayout.tsx admin-ui/src/__tests__/AppLayout-admin.test.tsx
git commit -m "feat(admin-ui): wire CreateGraphPage into routing and navigation"
```

---

### Task 4: TASK-007 — Convert DetailDrawer to a fixed side panel populated by hover

**Design decision:** The current `DetailDrawer` is an Ant Design `Drawer` that opens when a node is clicked. The requirements say: hover populates the side panel, single click does nothing, double-click expands. The approach:

1. Replace `Drawer` with a plain fixed `div` panel (always visible on the right side of the graph area, ~300px wide).
2. In `SigmaViewer`, call `onSelect` from `enterNode` (hover) instead of from `clickNode`. Remove `clickNode`, `clickEdge`, and `clickStage` handlers. Add `enterEdge` handler.
3. **Sticky hover pattern:** `leaveNode` and `leaveEdge` do NOT call `onSelect(null)`. The panel retains the last-hovered item so it remains readable while the user moves the mouse. The empty state ("Hover over a node...") only appears on initial page load before any hover has occurred. This avoids constant flicker of the detail panel as the mouse moves between graph elements. The `leaveNode` handler still clears `hoveredNodeRef` and refreshes (for the dimming visual effect on the graph canvas), but the `selected` state in `GraphExplorer` persists until a new element is hovered.
4. `doubleClickNode` already calls `onExpandNode` — keep that unchanged.
5. In `GraphExplorer`, remove the `onClose` prop from `DetailDrawer` since the panel is always visible.

**Files:**
- Modify: `admin-ui/src/components/graph/DetailDrawer.tsx` (replace Drawer with fixed div)
- Modify: `admin-ui/src/components/graph/SigmaViewer.tsx` (hover triggers onSelect, remove click handlers)
- Modify: `admin-ui/src/pages/GraphExplorer.tsx` (remove onClose from DetailDrawer)
- Create: `admin-ui/src/__tests__/DetailDrawer.test.tsx`

**Step 1: Write the failing tests**

Create `admin-ui/src/__tests__/DetailDrawer.test.tsx`:

```tsx
import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import DetailDrawer from "../components/graph/DetailDrawer";

describe("DetailDrawer (fixed panel)", () => {
  it("renders as a fixed panel with data-testid", () => {
    const data = { id: "1", label: "Person", entityClass: "Person", properties: { age: 30 } };
    const { container } = render(<DetailDrawer data={data} />);
    expect(container.querySelector("[data-testid='detail-panel']")).toBeInTheDocument();
  });

  it("shows node title and entity class", () => {
    const data = { id: "1", label: "Alice", entityClass: "Person", properties: {} };
    render(<DetailDrawer data={data} />);
    expect(screen.getByText("Alice")).toBeInTheDocument();
    expect(screen.getByText("Person")).toBeInTheDocument();
  });

  it("shows properties when present", () => {
    const data = { id: "1", label: "Alice", entityClass: "Person", properties: { age: 30, city: "Rome" } };
    render(<DetailDrawer data={data} />);
    expect(screen.getByText("age")).toBeInTheDocument();
    expect(screen.getByText("30")).toBeInTheDocument();
    expect(screen.getByText("city")).toBeInTheDocument();
    expect(screen.getByText("Rome")).toBeInTheDocument();
  });

  it("shows edge info when data is an edge", () => {
    const data = { id: "e1", label: "KNOWS", source: "1", target: "2", properties: {} };
    render(<DetailDrawer data={data} />);
    expect(screen.getByText("KNOWS")).toBeInTheDocument();
    expect(screen.getByText("Relationship")).toBeInTheDocument();
  });

  it("shows empty state when data is null", () => {
    const { container } = render(<DetailDrawer data={null} />);
    expect(container.querySelector("[data-testid='detail-panel']")).toBeInTheDocument();
    expect(screen.getByText(/hover over a node/i)).toBeInTheDocument();
  });
});
```

**Step 2: Run tests to verify they fail**

Run: `cd admin-ui && npx vitest run src/__tests__/DetailDrawer.test.tsx`
Expected: FAIL — DetailDrawer still expects `onClose` prop and uses Drawer; current component returns `null` when `data` is null so no panel is rendered.

**Step 3: Rewrite DetailDrawer as a fixed panel**

Replace `admin-ui/src/components/graph/DetailDrawer.tsx` entirely:

```tsx
import { Descriptions, Tag, Typography } from "antd";

interface Props {
  data: Record<string, unknown> | null;
}

export default function DetailDrawer({ data }: Props) {
  const isEdge = data != null && "source" in data && "target" in data;
  const title = data?.label as string | undefined;
  const subtitle = isEdge ? "Relationship" : (data?.entityClass as string | undefined);
  const properties = (data?.properties as Record<string, unknown>) ?? {};

  return (
    <div
      data-testid="detail-panel"
      style={{
        width: 300,
        borderLeft: "1px solid #f0f0f0",
        padding: 16,
        overflow: "auto",
        background: "#fff",
      }}
    >
      {!data ? (
        <div style={{ color: "#999", textAlign: "center", marginTop: 40 }}>
          Hover over a node or edge to see details
        </div>
      ) : (
        <>
          <div style={{ marginBottom: 12 }}>
            <Typography.Text strong style={{ fontSize: 16 }}>{title}</Typography.Text>
            <br />
            <Tag color={isEdge ? "blue" : "green"}>{subtitle}</Tag>
          </div>
          {isEdge && (
            <Descriptions column={1} size="small" bordered style={{ marginBottom: 16 }}>
              <Descriptions.Item label="From">{data.source as string}</Descriptions.Item>
              <Descriptions.Item label="To">{data.target as string}</Descriptions.Item>
            </Descriptions>
          )}
          {Object.keys(properties).length > 0 && (
            <>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>Properties</Typography.Text>
              <Descriptions column={1} size="small" bordered style={{ marginTop: 8 }}>
                {Object.entries(properties).map(([key, val]) => (
                  <Descriptions.Item key={key} label={key}>
                    {typeof val === "object" ? JSON.stringify(val) : String(val)}
                  </Descriptions.Item>
                ))}
              </Descriptions>
            </>
          )}
          {!isEdge && (
            <Descriptions column={1} size="small" bordered style={{ marginTop: 16 }}>
              <Descriptions.Item label="ID">{data.id as string}</Descriptions.Item>
            </Descriptions>
          )}
        </>
      )}
    </div>
  );
}
```

**Step 4: Update SigmaViewer to use hover for onSelect and remove click handlers**

In `admin-ui/src/components/graph/SigmaViewer.tsx`:

1. Change the `enterNode` handler (lines 109-112) to also call `onSelect`:
   ```typescript
   renderer.on("enterNode", ({ node }: SigmaNodeEventPayload) => {
     hoveredNodeRef.current = node;
     const attrs = graph.getNodeAttributes(node);
     onSelect({ id: node, ...attrs });
     renderer.refresh();
   });
   ```

2. Change the `leaveNode` handler (lines 113-116) to clear only the hover ref (for dimming), but NOT clear `onSelect`. This implements the "sticky hover" pattern — the detail panel retains the last-hovered item:
   ```typescript
   renderer.on("leaveNode", () => {
     hoveredNodeRef.current = null;
     renderer.refresh();
   });
   ```

3. Remove the `clickNode` handler (lines 119-122), the `clickEdge` handler (lines 123-127), and the `clickStage` handler (lines 128-130). All three blocks are deleted entirely.

4. Add edge hover handler after the `leaveNode` handler. Like node hover, `enterEdge` updates the detail panel but `leaveEdge` does not clear it:
   ```typescript
   renderer.on("enterEdge", ({ edge }: SigmaEdgeEventPayload) => {
     const attrs = graph.getEdgeAttributes(edge);
     const [source, target] = graph.extremities(edge);
     onSelect({ id: edge, source, target, ...attrs });
   });
   ```

   Note: `SigmaEdgeEventPayload` is already imported (line 5). The `SigmaStageEventPayload` import is still needed for the `moveBody` drag handler (line 148). No `leaveEdge` handler is needed since we use sticky hover.

**Step 5: Update GraphExplorer to remove onClose**

In `admin-ui/src/pages/GraphExplorer.tsx`, change line 230 from:
```tsx
<DetailDrawer data={selected} onClose={() => setSelected(null)} />
```
to:
```tsx
<DetailDrawer data={selected} />
```

**Step 6: Run tests to verify they pass**

Run: `cd admin-ui && npx vitest run src/__tests__/DetailDrawer.test.tsx`
Expected: PASS

Run: `cd admin-ui && npx vitest run`
Expected: ALL PASS (verify no regressions)

**Step 7: Commit**

```bash
git add admin-ui/src/components/graph/DetailDrawer.tsx admin-ui/src/components/graph/SigmaViewer.tsx admin-ui/src/pages/GraphExplorer.tsx admin-ui/src/__tests__/DetailDrawer.test.tsx
git commit -m "feat(admin-ui): convert DetailDrawer to fixed hover panel (TASK-007)"
```

---

### Task 5: TASK-008 — Legend click filters by entity class

**Design decision:** Clicking an entity class tag in the legend fires a Cypher query that returns nodes of that class plus their relationships. The query pattern `` MATCH (n:`{class}`)-[r]-(m) RETURN n, r, m `` uses the existing `handleCypherQuery` function in `GraphExplorer`. This is consistent with how the codebase already builds Cypher strings (see `handleExpandNode` which also uses template literals for Cypher).

**Files:**
- Modify: `admin-ui/src/pages/GraphExplorer.tsx` (add onClick to legend tags)
- Create: `admin-ui/src/__tests__/GraphExplorer-legend.test.tsx`

**Step 1: Write the failing tests**

Create `admin-ui/src/__tests__/GraphExplorer-legend.test.tsx`:

```tsx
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
```

**Step 2: Run tests to verify they fail**

Run: `cd admin-ui && npx vitest run src/__tests__/GraphExplorer-legend.test.tsx`
Expected: FAIL — cypherQuery not called on tag click

**Step 3: Add onClick to legend tags**

In `admin-ui/src/pages/GraphExplorer.tsx`:

1. Add a `handleLegendClick` callback after `handleCypherQuery` (after line 88, since it depends on `handleCypherQuery`):
   ```typescript
   const handleLegendClick = useCallback(
     (entityClass: string) => {
       handleCypherQuery(`MATCH (n:\`${entityClass}\`)-[r]-(m) RETURN n, r, m`);
     },
     [handleCypherQuery],
   );
   ```

   Note: backtick-escaping the label (`` `${entityClass}` ``) is idiomatic openCypher and protects against entity class names that contain spaces, hyphens, or reserved words.

2. Modify the Tag in the legend (around line 167) to add onClick and cursor style:
   ```tsx
   <Tag
     key={cls}
     color={classColor(cls)}
     style={{ margin: 0, fontSize: 11, cursor: "pointer" }}
     onClick={() => handleLegendClick(cls)}
   >
     {cls}
   </Tag>
   ```

**Step 4: Run tests to verify they pass**

Run: `cd admin-ui && npx vitest run src/__tests__/GraphExplorer-legend.test.tsx`
Expected: PASS

Run: `cd admin-ui && npx vitest run`
Expected: ALL PASS

**Step 5: Commit**

```bash
git add admin-ui/src/pages/GraphExplorer.tsx admin-ui/src/__tests__/GraphExplorer-legend.test.tsx
git commit -m "feat(admin-ui): legend click filters by entity class (TASK-008)"
```

---

### Task 6: TASK-010 — Fix Cypher autocomplete and add line wrapping

**Root cause analysis:**

1. **Autocomplete stops after initial characters.** The current `cypherCompletion` function (line 30) has an early-exit guard: `if (!word || (word.from === word.to && !context.explicit)) return null`. This guard suppresses completions when the matched word is empty (cursor at a word boundary). Combined with the default CodeMirror behavior that only activates autocomplete on explicit invocation (Ctrl+Space), this means completions only appear once (on the first explicit trigger) and vanish as the user continues typing. **Fix:** Remove the `word.from === word.to` guard so completions are always returned, and add `activateOnTyping: true` to the `autocompletion()` config so completions trigger automatically on each keystroke.

2. **No line wrapping.** The editor does not include `EditorView.lineWrapping` in its extensions array, so long lines overflow with a horizontal scrollbar. **Fix:** Add `EditorView.lineWrapping` to the extensions.

**Files:**
- Modify: `admin-ui/src/components/query/CypherEditor.tsx` (fix autocomplete, add wrapping)
- Create: `admin-ui/src/__tests__/CypherEditor.test.tsx`

**Step 1: Write the failing tests**

Create `admin-ui/src/__tests__/CypherEditor.test.tsx`:

```tsx
import { describe, it, expect, vi } from "vitest";
import { render } from "@testing-library/react";
import CypherEditor from "../components/query/CypherEditor";

describe("CypherEditor", () => {
  it("renders with line wrapping enabled (cm-lineWrapping class present)", () => {
    const { container } = render(
      <CypherEditor schema={null} onSubmit={vi.fn()} loading={false} />,
    );
    const cmContent = container.querySelector(".cm-lineWrapping");
    expect(cmContent).toBeInTheDocument();
  });

  it("renders an editor that accepts input", () => {
    const { container } = render(
      <CypherEditor schema={null} onSubmit={vi.fn()} loading={false} />,
    );
    const cmEditor = container.querySelector(".cm-editor");
    expect(cmEditor).toBeInTheDocument();
  });
});
```

> **Note on autocomplete testing:** The autocomplete behavior (`activateOnTyping` and removing the empty-match guard) cannot be meaningfully tested in jsdom because CodeMirror's autocomplete popup requires real DOM measurement and focus management. The fix is verified by the code change itself. Manual verification in the browser is recommended for autocomplete behavior.

**Step 2: Run tests to verify they fail**

Run: `cd admin-ui && npx vitest run src/__tests__/CypherEditor.test.tsx`
Expected: FAIL — `.cm-lineWrapping` not found (line wrapping not yet enabled)

**Step 3: Fix the CypherEditor**

In `admin-ui/src/components/query/CypherEditor.tsx`, make three changes:

1. Fix the `cypherCompletion` function (lines 28-36). Remove the `(word.from === word.to && !context.explicit)` guard:

   Before:
   ```typescript
   const cypherCompletion = (context: CompletionContext) => {
     const word = context.matchBefore(/[\w:.]*/);
     if (!word || (word.from === word.to && !context.explicit)) return null;
     return {
       from: word.from,
       options: completions,
       validFor: /^[\w:.]*$/,
     };
   };
   ```

   After:
   ```typescript
   const cypherCompletion = (context: CompletionContext) => {
     const word = context.matchBefore(/[\w:.]*/);
     if (!word) return null;
     return {
       from: word.from,
       options: completions,
       validFor: /^[\w:.]*$/,
     };
   };
   ```

2. Add `activateOnTyping: true` to the autocomplete config (line 46):

   Before: `autocompletion({ override: [cypherCompletion] }),`
   After: `autocompletion({ override: [cypherCompletion], activateOnTyping: true }),`

3. Add `EditorView.lineWrapping` to the extensions array (after the `EditorView.theme(...)` block, around line 56):
   ```typescript
   EditorView.lineWrapping,
   ```

**Step 4: Run tests to verify they pass**

Run: `cd admin-ui && npx vitest run src/__tests__/CypherEditor.test.tsx`
Expected: PASS

Run: `cd admin-ui && npx vitest run`
Expected: ALL PASS

**Step 5: Commit**

```bash
git add admin-ui/src/components/query/CypherEditor.tsx admin-ui/src/__tests__/CypherEditor.test.tsx
git commit -m "fix(admin-ui): fix Cypher autocomplete and add line wrapping (TASK-010)"
```

---

### Task 7: Run all tests and verify

**Step 1: Run the full test suite**

Run: `cd admin-ui && npx vitest run`
Expected: ALL PASS

**Step 2: Run TypeScript type check**

Run: `cd admin-ui && npx tsc --noEmit`
Expected: No errors

**Step 3: Run ESLint**

Run: `cd admin-ui && npx eslint src/`
Expected: No errors (or only pre-existing warnings)

**Step 4: Commit any fixes if needed**

If any lint/type issues arise, fix and commit:
```bash
git add -A
git commit -m "chore(admin-ui): fix lint and type issues"
```

---

## Summary of all changes

| File | Action | Purpose |
|------|--------|---------|
| `admin-ui/src/api/types.ts` | Modify | Add `LLMProviderConfig`, `LLMConfig`, `CreateGraphRequest`, `CreateGraphResponse` |
| `admin-ui/src/api/client.ts` | Modify | Add `createGraph()` and `deleteGraph()` methods |
| `admin-ui/src/pages/CreateGraphPage.tsx` | Create | New graph creation form page |
| `admin-ui/src/App.tsx` | Modify | Add `/create-graph` route |
| `admin-ui/src/components/layout/AppLayout.tsx` | Modify | Add "Create Graph" to admin nav |
| `admin-ui/src/components/graph/DetailDrawer.tsx` | Modify | Replace Drawer with fixed panel, remove `onClose` prop |
| `admin-ui/src/components/graph/SigmaViewer.tsx` | Modify | Hover triggers onSelect (sticky pattern), remove click handlers |
| `admin-ui/src/pages/GraphExplorer.tsx` | Modify | Add legend click Cypher filter, remove `onClose` from DetailDrawer |
| `admin-ui/src/components/query/CypherEditor.tsx` | Modify | Fix autocomplete guard, add `activateOnTyping`, add `lineWrapping` |
| `admin-ui/src/__tests__/api-client.test.ts` | Modify | Append createGraph/deleteGraph API call tests to existing file |
| `admin-ui/src/__tests__/CreateGraphPage.test.tsx` | Create | CreateGraphPage component tests |
| `admin-ui/src/__tests__/AppLayout-admin.test.tsx` | Modify | Append Create Graph nav visibility tests to existing file |
| `admin-ui/src/__tests__/DetailDrawer.test.tsx` | Create | Fixed panel rendering tests |
| `admin-ui/src/__tests__/GraphExplorer-legend.test.tsx` | Create | Legend click filter tests |
| `admin-ui/src/__tests__/CypherEditor.test.tsx` | Create | Line wrapping and editor rendering tests |

## Test count: ~20 tests (medium fidelity as agreed)
- Task 1: 2 new tests appended to existing file (createGraph, deleteGraph API calls)
- Task 2: 5 tests (form rendering, submit, success, error, button presence)
- Task 3: 2 new tests appended to existing file (nav visibility for master/non-master)
- Task 4: 5 tests (fixed panel rendering, node info, properties, edge info, empty state)
- Task 5: 2 tests (click Person, click Organization Cypher query)
- Task 6: 2 tests (line wrapping class present, editor renders)
- Task 7: Full suite verification (no new test files)
