with source as (
    select *
    from {{ source('raw', 'finding_observations') }}
)

select
    observation_id,
    scan_id,
    fingerprint,
    schema_version,
    rule_id,
    title,
    description,
    severity,
    severity_rank,
    risk_score,
    risk_band,
    exposure,
    exploitability,
    finding_state,
    provider,
    resource_urn,
    resource_uid,
    resource_type,
    resource_name,
    resource_account,
    resource_region,
    resource_tags,
    control_ids,
    frameworks,
    location_path,
    location_start_line,
    remediation_summary,
    remediation_iac_patch,
    remediation_references,
    evidence,
    tags,
    scanner,
    scanner_version,
    observed_at,
    ingested_at
from source
