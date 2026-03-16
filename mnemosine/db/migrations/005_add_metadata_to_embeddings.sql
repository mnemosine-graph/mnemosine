-- 005_add_metadata_to_embeddings.sql
-- Adds per-entity metadata column for tenant isolation and provenance filtering.

ALTER TABLE mnemosine_mgmt.node_embeddings
    ADD COLUMN IF NOT EXISTS metadata JSONB NOT NULL DEFAULT '{}';

CREATE INDEX IF NOT EXISTS node_embeddings_metadata_gin
    ON mnemosine_mgmt.node_embeddings USING gin(metadata);
