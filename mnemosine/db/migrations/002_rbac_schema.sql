-- 002_rbac_schema.sql
-- RBAC: decouple api_keys from graph_id, add role_bindings with fixed role enum.

ALTER TABLE mnemosine_mgmt.api_keys DROP COLUMN IF EXISTS graph_id;
ALTER TABLE mnemosine_mgmt.api_keys ADD COLUMN IF NOT EXISTS name TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.role_bindings (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    api_key    TEXT NOT NULL REFERENCES mnemosine_mgmt.api_keys(key) ON DELETE CASCADE,
    graph_id   UUID NOT NULL REFERENCES mnemosine_mgmt.graphs(id) ON DELETE CASCADE,
    role       TEXT NOT NULL CHECK (role IN ('reader', 'writer', 'admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (api_key, graph_id, role)
);

CREATE INDEX IF NOT EXISTS role_bindings_api_key_idx
    ON mnemosine_mgmt.role_bindings (api_key);
CREATE INDEX IF NOT EXISTS role_bindings_graph_id_idx
    ON mnemosine_mgmt.role_bindings (graph_id);
