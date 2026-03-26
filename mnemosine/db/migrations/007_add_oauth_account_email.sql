-- 007_add_oauth_account_email.sql
-- fastapi-users SQLAlchemyBaseOAuthAccountTableUUID requires an account_email column.
-- This column was omitted from 006_user_auth.sql.

ALTER TABLE mnemosine_mgmt.oauth_accounts
    ADD COLUMN IF NOT EXISTS account_email TEXT;
