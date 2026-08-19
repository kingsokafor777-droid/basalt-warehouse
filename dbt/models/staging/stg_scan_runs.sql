with source as (
    select *
    from {{ source('raw', 'scan_runs') }}
)

select
    scan_id,
    batch_id,
    schema_version,
    scanner,
    scanner_version,
    scan_provider,
    scope_key,
    account as scan_account,
    regions,
    started_at,
    completed_at,
    duration_seconds,
    checks_run,
    scan_errors,
    status as scan_status,
    source_format,
    created_at
from source
