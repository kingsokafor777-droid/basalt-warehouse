with scans as (
    select
        scan_id,
        scope_key,
        completed_at,
        row_number() over (
            partition by scope_key
            order by completed_at, scan_id
        ) as scan_sequence
    from {{ ref('stg_scan_runs') }}
    where scan_status = 'complete'
),

presence as (
    select *
    from {{ ref('int_scan_finding_presence') }}
),

present_events as (
    select
        scope_key,
        scan_id,
        scan_completed_at as event_at,
        scan_sequence,
        fingerprint,
        rule_id,
        title,
        severity,
        severity_rank,
        risk_score,
        risk_band,
        exposure,
        exploitability,
        provider,
        resource_urn,
        resource_uid,
        resource_type,
        resource_name,
        resource_account,
        resource_region,
        control_ids,
        frameworks,
        location_path,
        location_start_line,
        remediation_summary,
        tags,
        observed_at,
        case
            when observation_number = 1 then 'new'
            when prior_scan_sequence = scan_sequence - 1 then 'persistent'
            else 'reopened'
        end as drift_event,
        cast(null as timestamp with time zone) as resolved_after_at
    from presence
),

resolved_events as (
    select
        current_scan.scope_key,
        current_scan.scan_id,
        current_scan.completed_at as event_at,
        current_scan.scan_sequence,
        prior.fingerprint,
        prior.rule_id,
        prior.title,
        prior.severity,
        prior.severity_rank,
        prior.risk_score,
        prior.risk_band,
        prior.exposure,
        prior.exploitability,
        prior.provider,
        prior.resource_urn,
        prior.resource_uid,
        prior.resource_type,
        prior.resource_name,
        prior.resource_account,
        prior.resource_region,
        prior.control_ids,
        prior.frameworks,
        prior.location_path,
        prior.location_start_line,
        prior.remediation_summary,
        prior.tags,
        prior.observed_at,
        'resolved' as drift_event,
        current_scan.completed_at as resolved_after_at
    from scans as current_scan
    inner join presence as prior
        on current_scan.scope_key = prior.scope_key
        and current_scan.scan_sequence = prior.scan_sequence + 1
    left join presence as current_presence
        on current_scan.scope_key = current_presence.scope_key
        and current_scan.scan_sequence = current_presence.scan_sequence
        and prior.fingerprint = current_presence.fingerprint
    where current_presence.fingerprint is null
)

select * from present_events
union all
select * from resolved_events
