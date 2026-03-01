import type {
  GraphSummary,
  QueryRequest,
  QueryResponse,
  CypherQueryRequest,
  CypherQueryResponse,
  GraphSchema,
} from "./types";

export class ApiClient {
  private apiKey: string;

  constructor(apiKey: string) {
    this.apiKey = apiKey;
  }

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const resp = await fetch(path, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        "X-API-Key": this.apiKey,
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
