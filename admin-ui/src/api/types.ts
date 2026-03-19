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

export interface GraphInfo {
  role: "reader" | "writer" | "admin" | "master";
  entity_classes: string[];
  relation_types: string[];
  properties: Record<string, string[]>;
}

export interface IngestionJob {
  id: string;
  graph_id: string;
  status: "pending" | "running" | "completed" | "failed";
  created_at: string;
  completed_at: string | null;
  result: { entities_created?: number; relations_created?: number } | null;
  error: string | null;
  file_name: string | null;
}

export interface ApiKey {
  key: string;
  name: string;
  created_at: string;
}

export interface RoleBinding {
  id: string;
  api_key: string;
  graph_id: string;
  role: "reader" | "writer" | "admin";
  created_at: string;
}

export interface CreateRoleBindingRequest {
  api_key: string;
  graph_id: string;
  role: "reader" | "writer" | "admin";
}

export interface OntologyResponse {
  yaml_content: string;
  updated_at: string;
}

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

export interface EntityClassCount {
  class_name: string;
  count: number;
}

export interface RecentJob {
  id: string;
  file_name: string | null;
  status: "pending" | "running" | "completed" | "failed";
  created_at: string;
  completed_at: string | null;
  entities_created: number | null;
  relations_created: number | null;
}

export interface GraphStats {
  entity_count: number;
  entity_classes: EntityClassCount[];
  relation_count: number;
  job_count: number;
  recent_jobs: RecentJob[];
}

export interface LLMProviderConfigMasked {
  provider: string;
  base_url: string;
  model: string;
  api_key: string; // masked in responses
}

export interface LLMConfigMasked {
  extraction: LLMProviderConfigMasked;
  embedding: LLMProviderConfigMasked;
}

export interface UserLimits {
  max_graphs: number;
  graphs_used: number;
  max_api_keys: number;
  api_keys_used: number;
  max_ingestion_jobs_per_month: number;
  ingestion_jobs_this_month: number;
}

export interface UserProfile {
  id: string;
  email: string;
  display_name: string | null;
  avatar_url: string | null;
  tier: string;
  limits: UserLimits;
}
