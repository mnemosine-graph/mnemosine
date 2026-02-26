-- 002_rbac_schema.sql
-- RBAC: decouple api_keys from graph_id, add role_bindings with fixed role enum.

-- Decouple api_keys from graph_id: graph access is now managed exclusively
-- via role_bindings. Existing api_key rows lose their direct graph association.
ALTER TABLE mnemosine_mgmt.api_keys DROP COLUMN IF EXISTS graph_id;

-- name is a human-readable label; empty string for pre-existing rows.
ALTER TABLE mnemosine_mgmt.api_keys ADD COLUMN IF NOT EXISTS name TEXT NOT NULL DEFAULT '';

-- role_bindings are treated as immutable: to change a binding, delete and re-insert.
CREATE TABLE IF NOT EXISTS mnemosine_mgmt.role_bindings (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    api_key    TEXT NOT NULL REFERENCES mnemosine_mgmt.api_keys(key) ON DELETE CASCADE,
    graph_id   UUID NOT NULL REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    role       TEXT NOT NULL CHECK (role IN ('reader', 'writer', 'admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (api_key, graph_id, role)
);

CREATE INDEX IF NOT EXISTS role_bindings_graph_id_idx
    ON mnemosine_mgmt.role_bindings (graph_id);
