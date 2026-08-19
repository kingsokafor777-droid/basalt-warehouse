with latest_scans as (
    select
        scope_key,
        max(scan_sequence) as latest_scan_sequence
    from {{ ref('int_scan_finding_presence') }}
    group by 1
)

select
    presence.scope_key,
    presence.scan_id as current_scan_id,
    presence.scan_completed_at as current_observed_at,
    presence.fingerprint,
    presence.rule_id,
    presence.title,
    presence.severity,
    presence.severity_rank,
    presence.risk_score,
    presence.risk_band,
    presence.exposure,
    presence.exploitability,
    presence.provider,
    presence.resource_urn,
    presence.resource_uid,
    presence.resource_type,
    presence.resource_name,
    presence.resource_account,
    presence.resource_region,
    presence.control_ids,
    presence.frameworks,
    presence.location_path,
    presence.location_start_line,
    presence.remediation_summary,
    presence.tags,
    presence.observed_at
from {{ ref('int_scan_finding_presence') }} as presence
inner join latest_scans
    on presence.scope_key = latest_scans.scope_key
    and presence.scan_sequence = latest_scans.latest_scan_sequence
