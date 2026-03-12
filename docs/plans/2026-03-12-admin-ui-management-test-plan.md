# Admin UI Management — Test Plan

**Implementation plan:** `docs/plans/2026-03-12-admin-ui-management.md`

**Strategy:** Medium fidelity (~30 tests). ApiClient admin methods, ApiKeysPage, RoleBindingsPage, OntologyPage, AppLayout-admin nav visibility. vitest + testing-library + userEvent, fetch mocking via vi.spyOn.

**Strategy reconciliation:** The implementation plan aligns with the agreed strategy. The plan specifies 5 tasks producing 4 test files with ~30 tests total. The mocking approach (vi.spyOn on globalThis.fetch for ApiClient, vi.mock on useAuth for pages) matches the existing codebase conventions seen in `api-client.test.ts` and `LoginPage.test.tsx`. No external services or paid APIs are needed. One minor addition: the plan's AppLayout tests assume an `authType` prop that does not exist yet (it will be added in Task 5), which is expected TDD behavior. No strategy changes required.

---

## Test file: `admin-ui/src/__tests__/api-client.test.ts`

Tests for the 8 new ApiClient methods plus 204 handling. Added to the existing test file.

### T01: listApiKeys calls GET /api-keys with master key header

- **id:** T01
- **title:** listApiKeys sends GET /api-keys with X-Master-Key
- **file:** `admin-ui/src/__tests__/api-client.test.ts`
- **setup:** Create `ApiClient("master-secret", "master_key")`. Mock `globalThis.fetch` to return `Response(JSON.stringify([]), { status: 200 })`.
- **actions:** Call `client.listApiKeys()`.
- **assertions:** `fetch` called with path `/api-keys`, headers containing `{ "X-Master-Key": "master-secret" }`.

### T02: createApiKey calls POST /api-keys with name in body

- **id:** T02
- **title:** createApiKey sends POST /api-keys with JSON name
- **file:** `admin-ui/src/__tests__/api-client.test.ts`
- **setup:** Mock fetch to return `Response(JSON.stringify({ key: "abc", name: "test" }), { status: 201 })`.
- **actions:** Call `client.createApiKey("test")`.
- **assertions:** `fetch` called with path `/api-keys`, method `POST`, body `JSON.stringify({ name: "test" })`.

### T03: revokeApiKey calls DELETE /api-keys/{key} and handles 204

- **id:** T03
- **title:** revokeApiKey sends DELETE and handles 204 response
- **file:** `admin-ui/src/__tests__/api-client.test.ts`
- **setup:** Mock fetch to return `Response(null, { status: 204 })`.
- **actions:** Call `client.revokeApiKey("abc123")`.
- **assertions:** `fetch` called with path `/api-keys/abc123`, method `DELETE`. No JSON parse error (204 handling works).

### T04: listRoleBindings calls GET /role-bindings

- **id:** T04
- **title:** listRoleBindings sends GET /role-bindings
- **file:** `admin-ui/src/__tests__/api-client.test.ts`
- **setup:** Mock fetch to return empty array with status 200.
- **actions:** Call `client.listRoleBindings()`.
- **assertions:** `fetch` called with path `/role-bindings`, headers containing `X-Master-Key`.

### T05: listRoleBindings passes filter params as query string

- **id:** T05
- **title:** listRoleBindings appends filter params to URL
- **file:** `admin-ui/src/__tests__/api-client.test.ts`
- **setup:** Mock fetch to return empty array.
- **actions:** Call `client.listRoleBindings({ api_key: "k1", graph_id: "g1" })`.
- **assertions:** `fetch` called with path `/role-bindings?api_key=k1&graph_id=g1`.

### T06: createRoleBinding calls POST /role-bindings

- **id:** T06
- **title:** createRoleBinding sends POST with binding body
- **file:** `admin-ui/src/__tests__/api-client.test.ts`
- **setup:** Mock fetch to return `{ id: "rb1", api_key: "k1", graph_id: "g1", role: "reader" }` with status 201.
- **actions:** Call `client.createRoleBinding({ api_key: "k1", graph_id: "g1", role: "reader" })`.
- **assertions:** `fetch` called with path `/role-bindings`, method `POST`, body matching the input.

### T07: deleteRoleBinding calls DELETE /role-bindings/{id}

- **id:** T07
- **title:** deleteRoleBinding sends DELETE and handles 204
- **file:** `admin-ui/src/__tests__/api-client.test.ts`
- **setup:** Mock fetch to return `Response(null, { status: 204 })`.
- **actions:** Call `client.deleteRoleBinding("rb1")`.
- **assertions:** `fetch` called with path `/role-bindings/rb1`, method `DELETE`.

### T08: getOntology calls GET /graphs/{id}/ontology

- **id:** T08
- **title:** getOntology sends GET with graph ID in path
- **file:** `admin-ui/src/__tests__/api-client.test.ts`
- **setup:** Mock fetch to return `{ yaml_content: "nodes: []", updated_at: "2026-01-01" }`.
- **actions:** Call `client.getOntology("g1")`.
- **assertions:** `fetch` called with path `/graphs/g1/ontology`, headers containing `X-Master-Key`.

### T09: uploadOntology calls PUT /graphs/{id}/ontology

- **id:** T09
- **title:** uploadOntology sends PUT with yaml_content in body
- **file:** `admin-ui/src/__tests__/api-client.test.ts`
- **setup:** Mock fetch to return `{ status: "ok" }`.
- **actions:** Call `client.uploadOntology("g1", "nodes:\n  - Person")`.
- **assertions:** `fetch` called with path `/graphs/g1/ontology`, method `PUT`, body `JSON.stringify({ yaml_content: "nodes:\n  - Person" })`.

---

## Test file: `admin-ui/src/__tests__/ApiKeysPage.test.tsx`

Tests for the API Keys management page component.

### T10: Renders table with API keys from server

- **id:** T10
- **title:** Displays API keys in table after loading
- **file:** `admin-ui/src/__tests__/ApiKeysPage.test.tsx`
- **setup:** Mock `useAuth` to return client with `listApiKeys` resolving to `[{ key: "key-abc", name: "Production", created_at: "2026-01-01T00:00:00Z" }]`.
- **actions:** Render `<ApiKeysPage />`.
- **assertions:** Text "Production" and "key-abc" are in the document after loading.

### T11: Shows empty state when no API keys exist

- **id:** T11
- **title:** Shows "No Data" when API keys list is empty
- **file:** `admin-ui/src/__tests__/ApiKeysPage.test.tsx`
- **setup:** Mock `listApiKeys` resolving to `[]`.
- **actions:** Render `<ApiKeysPage />`.
- **assertions:** Text matching `/no data/i` is in the document.

### T12: Creates a new API key via modal

- **id:** T12
- **title:** Create flow: open modal, type name, submit, show created key
- **file:** `admin-ui/src/__tests__/ApiKeysPage.test.tsx`
- **setup:** Mock `listApiKeys` resolving to `[]`. Mock `createApiKey` resolving to `{ key: "new-key-123", name: "Staging" }`.
- **actions:** Click "Create" button. In the modal dialog, type "Staging" into the name input. Click "OK".
- **assertions:** `createApiKey` called with `"Staging"`. Text "new-key-123" appears in a success alert.

### T13: Revokes an API key after Popconfirm

- **id:** T13
- **title:** Revoke flow: click Revoke, confirm, calls revokeApiKey
- **file:** `admin-ui/src/__tests__/ApiKeysPage.test.tsx`
- **setup:** Mock `listApiKeys` resolving to `[{ key: "key-to-revoke", name: "Old Key", created_at: "2026-01-01T00:00:00Z" }]`. Mock `revokeApiKey` resolving to `undefined`.
- **actions:** Wait for "Old Key" to appear. Click "Revoke" button. Click "Yes" in the Popconfirm.
- **assertions:** `revokeApiKey` called with `"key-to-revoke"`.

### T14: Shows error alert when list fails

- **id:** T14
- **title:** Displays error when listApiKeys rejects
- **file:** `admin-ui/src/__tests__/ApiKeysPage.test.tsx`
- **setup:** Mock `listApiKeys` rejecting with `new Error("401: Unauthorized")`.
- **actions:** Render `<ApiKeysPage />`.
- **assertions:** Text matching `/failed to load/i` is in the document.

---

## Test file: `admin-ui/src/__tests__/RoleBindingsPage.test.tsx`

Tests for the Role Bindings management page component.

### T15: Renders table with role bindings

- **id:** T15
- **title:** Displays role bindings in table after loading
- **file:** `admin-ui/src/__tests__/RoleBindingsPage.test.tsx`
- **setup:** Mock `useAuth` client with `listRoleBindings` resolving to `[{ id: "rb1", api_key: "key-1", graph_id: "g1", role: "reader", created_at: "2026-01-01T00:00:00Z" }]`. Mock `listApiKeys` and `listGraphs` resolving to `[]`.
- **actions:** Render `<RoleBindingsPage />`.
- **assertions:** Texts "key-1", "g1", and "reader" are in the document.

### T16: Shows empty state when no bindings exist

- **id:** T16
- **title:** Shows "No Data" when role bindings list is empty
- **file:** `admin-ui/src/__tests__/RoleBindingsPage.test.tsx`
- **setup:** Mock all list methods resolving to `[]`.
- **actions:** Render `<RoleBindingsPage />`.
- **assertions:** Text matching `/no data/i` is in the document.

### T17: Opens create modal with form fields

- **id:** T17
- **title:** Create button opens modal dialog
- **file:** `admin-ui/src/__tests__/RoleBindingsPage.test.tsx`
- **setup:** Mock `listRoleBindings` to `[]`. Mock `listApiKeys` to `[{ key: "key-1", name: "Prod", created_at: "" }]`. Mock `listGraphs` to `[{ id: "g1", name: "Medical KG", created_at: "" }]`.
- **actions:** Click "Create" button.
- **assertions:** A dialog element is in the document.

### T18: Deletes a role binding after Popconfirm

- **id:** T18
- **title:** Delete flow: click Delete, confirm, calls deleteRoleBinding
- **file:** `admin-ui/src/__tests__/RoleBindingsPage.test.tsx`
- **setup:** Mock `listRoleBindings` to `[{ id: "rb1", api_key: "key-1", graph_id: "g1", role: "reader", created_at: "2026-01-01T00:00:00Z" }]`. Mock `deleteRoleBinding` resolving to `undefined`.
- **actions:** Wait for "key-1" to appear. Click "Delete" button. Click "Yes" in the Popconfirm.
- **assertions:** `deleteRoleBinding` called with `"rb1"`.

### T19: Shows error when list fails

- **id:** T19
- **title:** Displays error when listRoleBindings rejects
- **file:** `admin-ui/src/__tests__/RoleBindingsPage.test.tsx`
- **setup:** Mock `listRoleBindings` rejecting with `new Error("401: Unauthorized")`. Mock `listApiKeys` and `listGraphs` resolving to `[]`.
- **actions:** Render `<RoleBindingsPage />`.
- **assertions:** Text matching `/failed to load/i` is in the document.

---

## Test file: `admin-ui/src/__tests__/OntologyPage.test.tsx`

Tests for the Ontology management page component.

### T20: Shows current ontology YAML content

- **id:** T20
- **title:** Displays YAML content from server in pre block
- **file:** `admin-ui/src/__tests__/OntologyPage.test.tsx`
- **setup:** Mock `useAuth` client with `getOntology` resolving to `{ yaml_content: "entity_classes:\n  - Person\n  - Organization", updated_at: "2026-01-01T00:00:00Z" }`.
- **actions:** Render `<OntologyPage graphId="g1" />`.
- **assertions:** Text "Person" is in the document.

### T21: Shows empty state when no ontology exists (404)

- **id:** T21
- **title:** Shows "no ontology" message on 404 error
- **file:** `admin-ui/src/__tests__/OntologyPage.test.tsx`
- **setup:** Mock `getOntology` rejecting with `new Error("404: No ontology found")`.
- **actions:** Render `<OntologyPage graphId="g1" />`.
- **assertions:** Text matching `/no ontology/i` is in the document.

### T22: Switches to edit mode and saves YAML

- **id:** T22
- **title:** Edit flow: click Edit, modify textarea, click Save, calls uploadOntology
- **file:** `admin-ui/src/__tests__/OntologyPage.test.tsx`
- **setup:** Mock `getOntology` resolving to `{ yaml_content: "entity_classes:\n  - Person", updated_at: "2026-01-01T00:00:00Z" }`. Mock `uploadOntology` resolving to `{ status: "ok" }`.
- **actions:** Wait for "Person" to appear. Click "Edit" button. Verify textarea has value `"entity_classes:\n  - Person"`. Clear textarea and type `"entity_classes:\n  - Animal"`. Click "Save" button.
- **assertions:** `uploadOntology` called with `("g1", "entity_classes:\n  - Animal")`.

### T23: Shows validation error from server on failed save

- **id:** T23
- **title:** Displays server error when uploadOntology rejects with 422
- **file:** `admin-ui/src/__tests__/OntologyPage.test.tsx`
- **setup:** Mock `getOntology` resolving to `{ yaml_content: "valid: yaml", updated_at: "2026-01-01T00:00:00Z" }`. Mock `uploadOntology` rejecting with `new Error("422: Invalid YAML")`.
- **actions:** Wait for "valid: yaml" to appear. Click "Edit". Click "Save".
- **assertions:** Text "422" is in the document (error alert shown).

---

## Test file: `admin-ui/src/__tests__/AppLayout-admin.test.tsx`

Tests for admin navigation visibility in AppLayout.

### T24: Shows admin tabs (API Keys, Role Bindings) when authType is master_key

- **id:** T24
- **title:** Admin Segmented visible for master_key users
- **file:** `admin-ui/src/__tests__/AppLayout-admin.test.tsx`
- **setup:** Mock `useAuth` returning client with `listGraphs` resolving to `[]` and `logout` mock. Wrap in `MemoryRouter`.
- **actions:** Render `<AppLayout selectedGraph={null} onGraphChange={fn} canWrite={false} authType="master_key"><div>content</div></AppLayout>`.
- **assertions:** Text matching `/api keys/i` and `/role bindings/i` are in the document.

### T25: Hides admin tabs when authType is api_key

- **id:** T25
- **title:** Admin Segmented hidden for api_key users
- **file:** `admin-ui/src/__tests__/AppLayout-admin.test.tsx`
- **setup:** Same as T24 but with `authType="api_key"`.
- **actions:** Render `<AppLayout selectedGraph={null} onGraphChange={fn} canWrite={false} authType="api_key"><div>content</div></AppLayout>`.
- **assertions:** `queryByText(/api keys/i)` and `queryByText(/role bindings/i)` are both `null`.

### T26: Shows Ontology tab when master_key and graph selected

- **id:** T26
- **title:** Ontology tab visible in graph-scoped nav for master_key with selected graph
- **file:** `admin-ui/src/__tests__/AppLayout-admin.test.tsx`
- **setup:** Same mock as T24.
- **actions:** Render `<AppLayout selectedGraph="g1" onGraphChange={fn} canWrite={true} authType="master_key"><div>content</div></AppLayout>`.
- **assertions:** Text matching `/ontology/i` is in the document.

### T27: Hides Ontology tab for api_key users even with graph selected

- **id:** T27
- **title:** Ontology tab hidden for non-master users
- **file:** `admin-ui/src/__tests__/AppLayout-admin.test.tsx`
- **setup:** Same mock as T24 but with `authType="api_key"`.
- **actions:** Render `<AppLayout selectedGraph="g1" onGraphChange={fn} canWrite={true} authType="api_key"><div>content</div></AppLayout>`.
- **assertions:** `queryByText(/ontology/i)` is `null`.

### T28: Hides Ontology tab when no graph is selected (even for master_key)

- **id:** T28
- **title:** Ontology tab hidden when no graph selected
- **file:** `admin-ui/src/__tests__/AppLayout-admin.test.tsx`
- **setup:** Same mock as T24.
- **actions:** Render `<AppLayout selectedGraph={null} onGraphChange={fn} canWrite={false} authType="master_key"><div>content</div></AppLayout>`.
- **assertions:** `queryByText(/ontology/i)` is `null` (the graph-scoped Segmented is not rendered when no graph is selected).

---

## Regression test in existing file

### T29: Existing api-client tests still pass after 204 handling change

- **id:** T29
- **title:** Existing fetch error handling unaffected by 204 change
- **file:** `admin-ui/src/__tests__/api-client.test.ts`
- **setup:** This is the existing test "throws on non-ok response" already in the file.
- **actions:** No change needed; the existing test covers that non-ok responses (like 403) still throw. The 204 handling must not break this because 204 is checked _after_ the `!resp.ok` guard.
- **assertions:** Existing test continues to pass: `expect(client.listGraphs()).rejects.toThrow("403")`.

### T30: Existing auth header tests still pass

- **id:** T30
- **title:** X-API-Key and X-Master-Key header tests unaffected
- **file:** `admin-ui/src/__tests__/api-client.test.ts`
- **setup:** These are the existing tests for header behavior.
- **actions:** No changes needed; run existing test suite to confirm regression safety.
- **assertions:** All 4 existing tests in `api-client.test.ts` pass unchanged.

---

## Summary

| File | New tests | Existing tests | Total |
|------|-----------|----------------|-------|
| `api-client.test.ts` | 9 (T01-T09) | 4 (T29-T30 cover regression) | 13 |
| `ApiKeysPage.test.tsx` | 5 (T10-T14) | 0 | 5 |
| `RoleBindingsPage.test.tsx` | 5 (T15-T19) | 0 | 5 |
| `OntologyPage.test.tsx` | 4 (T20-T23) | 0 | 4 |
| `AppLayout-admin.test.tsx` | 5 (T24-T28) | 0 | 5 |
| **Total** | **28 new** | **4 existing** | **32** |

All tests run via `cd admin-ui && npx vitest run`. No external services, Docker, or paid APIs required.
