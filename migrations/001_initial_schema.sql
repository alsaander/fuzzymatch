-- FuzzyMatch Pro - Initial Database Schema
-- DDL for PostgreSQL 16

BEGIN;

-- ============================================================
-- Sanctions reference table (partitioned by list_id)
-- ============================================================
CREATE TABLE sanctions_entries (
    entry_id        VARCHAR(64)     PRIMARY KEY,
    list_id         VARCHAR(32)     NOT NULL,
    list_version    TIMESTAMPTZ     NOT NULL,
    entry_type      VARCHAR(16)     NOT NULL CHECK (entry_type IN ('INDIVIDUAL','ENTITY')),
    entry_data      JSONB           NOT NULL,
    normalized_data JSONB           NOT NULL,
    is_active       BOOLEAN         NOT NULL DEFAULT TRUE,
    ingested_at     TIMESTAMPTZ     NOT NULL DEFAULT NOW()
) PARTITION BY LIST (list_id);

CREATE INDEX idx_sanctions_tokens ON sanctions_entries
    USING GIN ((normalized_data -> 'tokens'));
CREATE INDEX idx_sanctions_phonetic ON sanctions_entries
    USING GIN ((normalized_data -> 'phonetic_keys'));

-- ============================================================
-- List metadata table
-- ============================================================
CREATE TABLE list_metadata (
    list_id         VARCHAR(32)     PRIMARY KEY,
    list_version    TIMESTAMPTZ     NOT NULL,
    entry_count     INTEGER         NOT NULL DEFAULT 0,
    checksum        VARCHAR(128),
    ingested_at     TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- ============================================================
-- Audit log (append-only, partitioned by month)
-- ============================================================
CREATE TABLE screening_audit_log (
    audit_id            UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id          UUID            NOT NULL,
    client_ref          VARCHAR(128),
    screened_at         TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    subject_snapshot    JSONB           NOT NULL,
    engine_version      VARCHAR(32)     NOT NULL,
    algorithm_config    JSONB           NOT NULL,
    matches             JSONB           NOT NULL,
    final_disposition   VARCHAR(16)     NOT NULL CHECK (
        final_disposition IN ('AUTO_BLOCK','MANUAL_REVIEW','CLEAR')
    ),
    processing_ms       INTEGER         NOT NULL
) PARTITION BY RANGE (screened_at);

-- Monthly partitions (2026 example)
CREATE TABLE screening_audit_log_2026_01 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-01-01') TO ('2026-02-01');
CREATE TABLE screening_audit_log_2026_02 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-02-01') TO ('2026-03-01');
CREATE TABLE screening_audit_log_2026_03 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-03-01') TO ('2026-04-01');
CREATE TABLE screening_audit_log_2026_04 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-04-01') TO ('2026-05-01');
CREATE TABLE screening_audit_log_2026_05 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-05-01') TO ('2026-06-01');
CREATE TABLE screening_audit_log_2026_06 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-06-01') TO ('2026-07-01');
CREATE TABLE screening_audit_log_2026_07 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-07-01') TO ('2026-08-01');
CREATE TABLE screening_audit_log_2026_08 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-08-01') TO ('2026-09-01');
CREATE TABLE screening_audit_log_2026_09 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-09-01') TO ('2026-10-01');
CREATE TABLE screening_audit_log_2026_10 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-10-01') TO ('2026-11-01');
CREATE TABLE screening_audit_log_2026_11 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');
CREATE TABLE screening_audit_log_2026_12 PARTITION OF screening_audit_log
    FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');

-- Future partitions: create via pg_partman or monthly cron job
-- Example: CREATE TABLE screening_audit_log_2026_07 PARTITION OF screening_audit_log
--     FOR VALUES FROM ('2026-07-01') TO ('2026-08-01');

-- Prevent deletions (regulatory requirement)
CREATE RULE no_delete_audit AS
    ON DELETE TO screening_audit_log DO INSTEAD NOTHING;

-- ============================================================
-- Audit checksums (tamper detection)
-- ============================================================
CREATE TABLE audit_checksums (
    audit_id        UUID            PRIMARY KEY REFERENCES screening_audit_log(audit_id),
    checksum        VARCHAR(64)     NOT NULL,
    computed_at     TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- ============================================================
-- Audit access log
-- ============================================================
CREATE TABLE audit_access_log (
    access_id       UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    audit_id        UUID            NOT NULL REFERENCES screening_audit_log(audit_id),
    accessed_by     VARCHAR(128)    NOT NULL,
    accessed_at     TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    access_reason   VARCHAR(256),
    ip_address      INET
);

-- ============================================================
-- Algorithm config change log (regulatory governance)
-- ============================================================
CREATE TABLE config_change_log (
    change_id       UUID            PRIMARY KEY DEFAULT gen_random_uuid(),
    changed_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    prev_version    VARCHAR(32)     NOT NULL,
    new_version     VARCHAR(32)     NOT NULL,
    config_diff     JSONB           NOT NULL,
    change_rationale TEXT           NOT NULL,
    approved_by     VARCHAR(128)    NOT NULL,
    config_hash     VARCHAR(128)    NOT NULL
);

-- ============================================================
-- Redis token index (reference only; managed by application)
-- Token index entries are stored in Redis as:
--   token:{token} -> Set<entry_id>
-- ============================================================

-- ============================================================
-- Row-level security for audit read isolation
-- ============================================================
ALTER TABLE screening_audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_access_log ENABLE ROW LEVEL SECURITY;

-- Create roles
CREATE ROLE screen_write;
CREATE ROLE audit_read;

-- Grant privileges
GRANT INSERT ON screening_audit_log TO screen_write;
GRANT SELECT ON screening_audit_log TO audit_read;
GRANT SELECT, INSERT ON audit_access_log TO audit_read;

COMMIT;
