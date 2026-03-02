import type {
  GraphSummary,
  QueryRequest,
  QueryResponse,
  CypherQueryRequest,
  CypherQueryResponse,
  GraphSchema,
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

  getSchema(graphId: string): Promise<GraphSchema> {
    return this.request(`/graphs/${graphId}/schema`);
  }
}
