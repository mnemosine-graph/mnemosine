-- 002_add_node_description.sql
-- Add description column for semantic indexing text.

ALTER TABLE mnemosine_mgmt.node_embeddings
    ADD COLUMN IF NOT EXISTS description TEXT NOT NULL DEFAULT '';
