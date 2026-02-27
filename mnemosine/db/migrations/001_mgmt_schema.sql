-- 001_mgmt_schema.sql
-- Management schema for Mnemosine: graph registry, API keys, jobs, embeddings.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS age;
LOAD 'age';
SET search_path = ag_catalog, "$user", public;

CREATE SCHEMA IF NOT EXISTS mnemosine_mgmt;

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.graphs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name        TEXT NOT NULL,
    llm_config  JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.api_keys (
    key         TEXT PRIMARY KEY,
    graph_id    UUID NOT NULL REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.ontologies (
    graph_id    UUID PRIMARY KEY REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    yaml_content TEXT NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.ingestion_jobs (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    graph_id     UUID NOT NULL REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    status       TEXT NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    result       JSONB,
    error        TEXT
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.node_embeddings (
    id          BIGSERIAL PRIMARY KEY,
    graph_id    UUID NOT NULL,
    entity_id   TEXT NOT NULL,
    entity_name TEXT NOT NULL,
    embedding   vector(1536),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (graph_id, entity_id)
);

CREATE INDEX IF NOT EXISTS node_embeddings_hnsw
    ON mnemosine_mgmt.node_embeddings
    USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS ingestion_jobs_graph_id_idx
    ON mnemosine_mgmt.ingestion_jobs (graph_id);

CREATE INDEX IF NOT EXISTS api_keys_graph_id_idx
    ON mnemosine_mgmt.api_keys (graph_id);
