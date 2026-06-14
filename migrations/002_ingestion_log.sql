-- FuzzyMatch Pro - Ingestion Log
-- Tracks all ingestion runs for all sources

BEGIN;

CREATE TABLE IF NOT EXISTS ingestion_log (
    log_id          UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    list_id         VARCHAR(32)     NOT NULL,
    started_at      TIMESTAMPTZ     NOT NULL,
    completed_at    TIMESTAMPTZ,
    status          VARCHAR(16)     NOT NULL CHECK (status IN ('RUNNING','SUCCESS','FAILED')),
    entries_added   INTEGER,
    entries_updated INTEGER,
    error_message   TEXT
);

CREATE INDEX idx_ingestion_log_list_id ON ingestion_log (list_id);
CREATE INDEX idx_ingestion_log_started_at ON ingestion_log (started_at DESC);

COMMIT;
