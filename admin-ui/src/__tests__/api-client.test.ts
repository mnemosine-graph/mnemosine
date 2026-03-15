import { describe, it, expect, vi, beforeEach } from "vitest";
import { ApiClient } from "../api/client";

describe("ApiClient", () => {
  let client: ApiClient;

  beforeEach(() => {
    client = new ApiClient("test-api-key");
    vi.restoreAllMocks();
  });

  it("sends X-API-Key header on all requests", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );
    await client.listGraphs();
    expect(spy).toHaveBeenCalledWith(
      "/graphs",
      expect.objectContaining({
        headers: expect.objectContaining({ "X-API-Key": "test-api-key" }),
      }),
    );
  });

  it("throws on non-ok response", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response('{"detail":"forbidden"}', { status: 403 }),
    );
    await expect(client.listGraphs()).rejects.toThrow("403");
  });

  it("sends X-Master-Key header when authType is master_key", async () => {
    const masterClient = new ApiClient("master-secret", "master_key");
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );
    await masterClient.listGraphs();
    expect(spy).toHaveBeenCalledWith(
      "/graphs",
      expect.objectContaining({
        headers: expect.objectContaining({ "X-Master-Key": "master-secret" }),
      }),
    );
    expect(spy).not.toHaveBeenCalledWith(
      "/graphs",
      expect.objectContaining({
        headers: expect.objectContaining({ "X-API-Key": "master-secret" }),
      }),
    );
  });

  it("sends X-API-Key header when authType is api_key (default)", async () => {
    const apiClient = new ApiClient("api-key-value", "api_key");
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200 }),
    );
    await apiClient.listGraphs();
    expect(spy).toHaveBeenCalledWith(
      "/graphs",
      expect.objectContaining({
        headers: expect.objectContaining({ "X-API-Key": "api-key-value" }),
      }),
    );
  });
});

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
