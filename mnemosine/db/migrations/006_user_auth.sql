-- 006_user_auth.sql

-- FastAPI-Users requires hashed_password, is_verified, is_superuser even in OAuth-only setups.
-- display_name and avatar_url are custom fields added to the base model.
CREATE TABLE IF NOT EXISTS mnemosine_mgmt.users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           TEXT UNIQUE NOT NULL,
    hashed_password TEXT NOT NULL DEFAULT '',  -- unused in OAuth-only mode
    is_active       BOOLEAN NOT NULL DEFAULT true,
    is_superuser    BOOLEAN NOT NULL DEFAULT false,
    is_verified     BOOLEAN NOT NULL DEFAULT true,  -- auto-verified via OAuth
    display_name    TEXT,
    avatar_url      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.oauth_accounts (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       UUID NOT NULL REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE,
    oauth_name    TEXT NOT NULL,
    account_id    TEXT NOT NULL,
    access_token  TEXT NOT NULL,
    expires_at    INTEGER,
    refresh_token TEXT,
    UNIQUE (oauth_name, account_id)
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.user_limits (
    user_id                        UUID PRIMARY KEY REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE,
    tier                           TEXT NOT NULL DEFAULT 'free',
    max_graphs                     INTEGER NOT NULL DEFAULT 3,
    max_api_keys                   INTEGER NOT NULL DEFAULT 5,
    max_ingestion_jobs_per_month   INTEGER NOT NULL DEFAULT 50
);

CREATE TABLE IF NOT EXISTS mnemosine_mgmt.user_llm_config (
    user_id    UUID PRIMARY KEY REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE,
    llm_config JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE mnemosine_mgmt.graphs
    ADD COLUMN IF NOT EXISTS owner_id UUID REFERENCES mnemosine_mgmt.users(id) ON DELETE SET NULL;

ALTER TABLE mnemosine_mgmt.api_keys
    ADD COLUMN IF NOT EXISTS owner_id UUID REFERENCES mnemosine_mgmt.users(id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS users_email_idx ON mnemosine_mgmt.users (email);
CREATE INDEX IF NOT EXISTS graphs_owner_id_idx ON mnemosine_mgmt.graphs (owner_id);
CREATE INDEX IF NOT EXISTS api_keys_owner_id_idx ON mnemosine_mgmt.api_keys (owner_id);
