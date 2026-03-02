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
