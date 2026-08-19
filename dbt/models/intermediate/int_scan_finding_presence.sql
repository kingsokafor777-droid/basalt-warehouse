with eligible_scans as (
    select
        scan_id,
        scope_key,
        scanner,
        scan_provider,
        completed_at,
        row_number() over (
            partition by scope_key
            order by completed_at, scan_id
        ) as scan_sequence
    from {{ ref('stg_scan_runs') }}
    where scan_status = 'complete'
),

presence as (
    select
        scans.scope_key,
        scans.scanner as scan_scanner,
        scans.scan_provider as scan_provider,
        scans.scan_id,
        scans.completed_at as scan_completed_at,
        scans.scan_sequence,
        findings.fingerprint,
        findings.rule_id,
        findings.title,
        findings.severity,
        findings.severity_rank,
        findings.risk_score,
        findings.risk_band,
        findings.exposure,
        findings.exploitability,
        findings.provider,
        findings.resource_urn,
        findings.resource_uid,
        findings.resource_type,
        findings.resource_name,
        findings.resource_account,
        findings.resource_region,
        findings.control_ids,
        findings.frameworks,
        findings.location_path,
        findings.location_start_line,
        findings.remediation_summary,
        findings.tags,
        findings.observed_at,
        row_number() over (
            partition by scans.scope_key, findings.fingerprint
            order by scans.scan_sequence
        ) as observation_number,
        lag(scans.scan_sequence) over (
            partition by scans.scope_key, findings.fingerprint
            order by scans.scan_sequence
        ) as prior_scan_sequence
    from eligible_scans as scans
    inner join {{ ref('stg_finding_observations') }} as findings
        on scans.scan_id = findings.scan_id
)

select *
from presence
