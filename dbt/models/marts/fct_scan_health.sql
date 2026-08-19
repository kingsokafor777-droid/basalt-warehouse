select
    completed_at,
    scope_key,
    scanner,
    scanner_version,
    scan_provider,
    source_format,
    scan_status,
    checks_run,
    duration_seconds,
    json_array_length(scan_errors) as error_count,
    case
        when scan_status = 'complete' then true
        else false
    end as is_authoritative_for_drift
from {{ ref('stg_scan_runs') }}
