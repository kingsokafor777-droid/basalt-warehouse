CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.schema_migrations (
    version VARCHAR PRIMARY KEY,
    checksum VARCHAR NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT current_timestamp
);

CREATE TABLE IF NOT EXISTS raw.ingest_batches (
    batch_id UUID PRIMARY KEY,
    source_path VARCHAR NOT NULL,
    source_sha256 VARCHAR NOT NULL UNIQUE,
    source_format VARCHAR NOT NULL CHECK (source_format IN ('basalt', 'jsonl')),
    ingested_at TIMESTAMPTZ NOT NULL,
    accepted_records INTEGER NOT NULL CHECK (accepted_records >= 0),
    rejected_records INTEGER NOT NULL CHECK (rejected_records >= 0),
    status VARCHAR NOT NULL CHECK (status IN ('committed', 'duplicate')),
    warehouse_version VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS raw.scan_runs (
    scan_id UUID PRIMARY KEY,
    batch_id UUID NOT NULL REFERENCES raw.ingest_batches(batch_id),
    schema_version VARCHAR NOT NULL,
    scanner VARCHAR NOT NULL,
    scanner_version VARCHAR NOT NULL,
    scan_provider VARCHAR NOT NULL,
    scope_key VARCHAR NOT NULL,
    account VARCHAR,
    regions JSON NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ NOT NULL,
    duration_seconds DOUBLE,
    checks_run INTEGER NOT NULL CHECK (checks_run >= 0),
    scan_errors JSON NOT NULL,
    status VARCHAR NOT NULL CHECK (status IN ('complete', 'completed_with_errors')),
    source_format VARCHAR NOT NULL CHECK (source_format IN ('basalt', 'jsonl')),
    created_at TIMESTAMPTZ NOT NULL,
    CHECK (completed_at >= started_at)
);

CREATE TABLE IF NOT EXISTS raw.finding_observations (
    observation_id UUID PRIMARY KEY,
    scan_id UUID NOT NULL REFERENCES raw.scan_runs(scan_id),
    fingerprint VARCHAR NOT NULL,
    schema_version VARCHAR NOT NULL,
    rule_id VARCHAR NOT NULL,
    title VARCHAR NOT NULL,
    description VARCHAR NOT NULL,
    severity VARCHAR NOT NULL,
    severity_rank INTEGER NOT NULL CHECK (severity_rank BETWEEN 1 AND 4),
    risk_score INTEGER NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    risk_band VARCHAR NOT NULL,
    exposure VARCHAR NOT NULL,
    exploitability VARCHAR NOT NULL,
    finding_state VARCHAR NOT NULL,
    provider VARCHAR NOT NULL,
    resource_urn VARCHAR NOT NULL,
    resource_uid VARCHAR NOT NULL,
    resource_type VARCHAR NOT NULL,
    resource_name VARCHAR,
    resource_account VARCHAR,
    resource_region VARCHAR,
    resource_tags JSON NOT NULL,
    control_ids JSON NOT NULL,
    frameworks JSON NOT NULL,
    location_path VARCHAR,
    location_start_line INTEGER,
    remediation_summary VARCHAR,
    remediation_iac_patch VARCHAR,
    remediation_references JSON NOT NULL,
    evidence JSON NOT NULL,
    tags JSON NOT NULL,
    scanner VARCHAR NOT NULL,
    scanner_version VARCHAR NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    raw_payload JSON NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL,
    UNIQUE (scan_id, fingerprint)
);

CREATE INDEX IF NOT EXISTS idx_scan_runs_scope_completed
    ON raw.scan_runs(scope_key, completed_at);
CREATE INDEX IF NOT EXISTS idx_observations_scan_fingerprint
    ON raw.finding_observations(scan_id, fingerprint);
CREATE INDEX IF NOT EXISTS idx_observations_fingerprint_observed
    ON raw.finding_observations(fingerprint, observed_at);
