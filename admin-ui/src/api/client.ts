import type {
  GraphSummary,
  QueryRequest,
  QueryResponse,
  CypherQueryRequest,
  CypherQueryResponse,
  GraphInfo,
  IngestionJob,
} from "./types";

export type AuthType = "api_key" | "master_key";

export class ApiClient {
  private key: string;
  private authType: AuthType;

  constructor(key: string, authType: AuthType = "api_key") {
    this.key = key;
    this.authType = authType;
  }

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const authHeader: Record<string, string> =
      this.authType === "master_key"
        ? { "X-Master-Key": this.key }
        : { "X-API-Key": this.key };

    const resp = await fetch(path, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...authHeader,
        ...init?.headers,
      },
    });
    if (!resp.ok) {
      const body = await resp.text();
      throw new Error(`${resp.status}: ${body}`);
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

  listJobs(graphId: string): Promise<IngestionJob[]> {
    return this.request(`/graphs/${graphId}/jobs`);
  }

  async ingest(graphId: string, file: File): Promise<{ job_id: string }> {
    const formData = new FormData();
    formData.append("file", file);
    const authHeader: Record<string, string> =
      this.authType === "master_key"
        ? { "X-Master-Key": this.key }
        : { "X-API-Key": this.key };
    const resp = await fetch(`/graphs/${graphId}/ingest`, {
      method: "POST",
      headers: authHeader,
      body: formData,
    });
    if (!resp.ok) {
      const body = await resp.text();
      throw new Error(`${resp.status}: ${body}`);
    }
    return resp.json();
  }
}
