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
  LLMConfig,
  CreateGraphRequest,
  CreateGraphResponse,
  GraphStats,
  UserProfile,
  LLMConfigMasked,
} from "./types";

export type AuthType = "api_key" | "master_key" | "jwt";

export class ApiClient {
  private key: string;
  private authType: AuthType;

  constructor(key: string, authType: AuthType = "api_key") {
    this.key = key;
    this.authType = authType;
  }

  private authHeaders(): Record<string, string> {
    if (this.authType === "master_key") return { "X-Master-Key": this.key };
    if (this.authType === "jwt") return { "Authorization": `Bearer ${this.key}` };
    return { "X-API-Key": this.key };
  }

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

  listGraphs(): Promise<GraphSummary[]> {
    return this.request("/graphs");
  }

  query(graphId: string, body: QueryRequest): Promise<QueryResponse> {
    return this.request(`/graphs/${graphId}/query`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  }

  cypherQuery(graphId: string, body: CypherQueryRequest): Promise<CypherQueryResponse> {
    return this.request(`/graphs/${graphId}/query/cypher`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  }

  getGraphInfo(graphId: string): Promise<GraphInfo> {
    return this.request(`/graphs/${graphId}/info`);
  }

  getGraphStats(graphId: string): Promise<GraphStats> {
    return this.request(`/graphs/${graphId}/stats`);
  }

  listJobs(graphId: string): Promise<IngestionJob[]> {
    return this.request(`/graphs/${graphId}/jobs`);
  }

  async ingest(graphId: string, file: File): Promise<{ job_id: string }> {
    const formData = new FormData();
    formData.append("file", file);
    const resp = await fetch(`/graphs/${graphId}/ingest`, {
      method: "POST",
      headers: this.authHeaders(),
      body: formData,
    });
    if (!resp.ok) {
      const body = await resp.text();
      throw new Error(`${resp.status}: ${body}`);
    }
    return resp.json();
  }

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

  // --- User Profile ---

  getMe(): Promise<UserProfile> {
    return this.request<UserProfile>("/me");
  }

  getLlmConfig(): Promise<LLMConfigMasked> {
    return this.request<LLMConfigMasked>("/me/llm-config");
  }

  putLlmConfig(config: LLMConfig): Promise<LLMConfigMasked> {
    return this.request<LLMConfigMasked>("/me/llm-config", {
      method: "PUT",
      body: JSON.stringify(config),
    });
  }

  deleteLlmConfig(): Promise<void> {
    return this.request<void>("/me/llm-config", { method: "DELETE" });
  }

  deleteMe(): Promise<void> {
    return this.request<void>("/me", { method: "DELETE" });
  }
}
