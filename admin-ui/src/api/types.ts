export interface GraphSummary {
  id: string;
  name: string;
  created_at: string;
}

export interface QueryOptions {
  max_hops?: number;
  top_k?: number;
  context_budget?: number;
}

export interface QueryRequest {
  query: string;
  strategy: "khop" | "hybrid" | "pcst";
  options: QueryOptions;
  generate: boolean;
  output_format: string;
}

export interface SubgraphEntity {
  id: string;
  name: string;
  class: string;
  properties: Record<string, unknown>;
}

export interface SubgraphRelation {
  relation: string;
  from_id: string;
  to_id: string;
}

export interface QueryResponse {
  answer: string | null;
  subgraph: {
    entities: SubgraphEntity[];
    relations: SubgraphRelation[];
  } | null;
  sources: string[];
}

export interface CypherQueryRequest {
  cypher: string;
  output_format: string;
}

export interface CypherQueryResponse {
  rows: Record<string, unknown>[];
  columns: string[];
  count: number;
  formatted: string | null;
}

export interface GraphSchema {
  entity_classes: string[];
  relation_types: string[];
  properties: Record<string, string[]>;
}
