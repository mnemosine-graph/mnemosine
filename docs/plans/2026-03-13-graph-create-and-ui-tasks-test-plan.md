# Test Plan: Graph Creation & UI Tasks

> Concrete, executable test plan for the graph creation feature and UI tasks (TASK-007, TASK-008, TASK-010).

---

## 1. `admin-ui/src/__tests__/api-client.test.ts` — **MODIFY** (append)

Append a new `describe("ApiClient graph methods", ...)` block after the existing `describe("ApiClient admin methods", ...)`.

| # | `it(...)` description |
|---|----------------------|
| 1 | `createGraph calls POST /graphs with name and llm_config` |
| 2 | `deleteGraph calls DELETE /graphs/{id}` |

**New tests: 2** (existing file has 12 tests; total after: 14)

---

## 2. `admin-ui/src/__tests__/CreateGraphPage.test.tsx` — **CREATE**

New file with `describe("CreateGraphPage", ...)`.

| # | `it(...)` description |
|---|----------------------|
| 1 | `renders the form with graph name and LLM config fields` |
| 2 | `submits form and calls createGraph with correct payload` |
| 3 | `shows success message after creation` |
| 4 | `shows error message on failure` |
| 5 | `disables submit button when required fields are empty` |

**New tests: 5**

---

## 3. `admin-ui/src/__tests__/AppLayout-admin.test.tsx` — **MODIFY** (append)

Append 2 `it` blocks to the existing `describe("AppLayout admin navigation", ...)`.

| # | `it(...)` description |
|---|----------------------|
| 1 | `shows Create Graph tab when authType is master_key` |
| 2 | `hides Create Graph tab when authType is api_key` |

**New tests: 2** (existing file has 5 tests; total after: 7)

---

## 4. `admin-ui/src/__tests__/DetailDrawer.test.tsx` — **CREATE**

New file with `describe("DetailDrawer (fixed panel)", ...)`.

| # | `it(...)` description |
|---|----------------------|
| 1 | `renders as a fixed panel with data-testid` |
| 2 | `shows node title and entity class` |
| 3 | `shows properties when present` |
| 4 | `shows edge info when data is an edge` |
| 5 | `shows empty state when data is null` |

**New tests: 5**

---

## 5. `admin-ui/src/__tests__/GraphExplorer-legend.test.tsx` — **CREATE**

New file with `describe("GraphExplorer legend click", ...)`.

| # | `it(...)` description |
|---|----------------------|
| 1 | `clicking entity class tag fires a Cypher query filtering by that class` |
| 2 | `clicking different entity class fires query for that class` |

**New tests: 2**

---

## 6. `admin-ui/src/__tests__/CypherEditor.test.tsx` — **CREATE**

New file with `describe("CypherEditor", ...)`.

| # | `it(...)` description |
|---|----------------------|
| 1 | `renders with line wrapping enabled (cm-lineWrapping class present)` |
| 2 | `renders an editor that accepts input` |

**New tests: 2**

---

## Summary

| Test file | Action | New tests | Total in file |
|-----------|--------|-----------|---------------|
| `api-client.test.ts` | Modify | 2 | 14 |
| `CreateGraphPage.test.tsx` | Create | 5 | 5 |
| `AppLayout-admin.test.tsx` | Modify | 2 | 7 |
| `DetailDrawer.test.tsx` | Create | 5 | 5 |
| `GraphExplorer-legend.test.tsx` | Create | 2 | 2 |
| `CypherEditor.test.tsx` | Create | 2 | 2 |

**Total new tests: 18**

---

## Reconciliation with approved strategy

| Strategy area | Approved range | Plan count | Notes |
|---------------|---------------|------------|-------|
| Graph Creation (ApiClient + CreateGraphPage + route guard + nav) | 6–8 | 9 | 2 API + 5 form + 2 nav = 9. Slightly above range due to the form having 5 distinct behaviors (render, submit, success, error, button). |
| TASK-007 Fixed Drawer | 3–4 | 5 | Adds 2 granular checks (node title+class, properties) beyond the 3 core scenarios. |
| TASK-008 Legend Filter | 2–3 | 2 | Within range. |
| TASK-010 Autocomplete + Wrapping | 2–3 | 2 | Within range. Autocomplete fix is code-only (not testable in jsdom). |
| **Total** | **18–22** | **18** | At the low end of the approved range. |
