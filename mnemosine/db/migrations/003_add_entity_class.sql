-- 003_add_entity_class.sql
-- Add entity_class column to node_embeddings for proper Cypher MERGE labels.

ALTER TABLE mnemosine_mgmt.node_embeddings
    ADD COLUMN IF NOT EXISTS entity_class TEXT NOT NULL DEFAULT '';
