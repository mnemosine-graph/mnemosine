ALTER TABLE mnemosine_mgmt.ingestion_jobs
    ADD COLUMN IF NOT EXISTS file_name TEXT;
