-- Current high-risk posture by scope and resource.
select
    scope_key,
    provider,
    severity,
    risk_score,
    rule_id,
    resource_urn,
    remediation_summary,
    current_observed_at
from analytics.fct_current_findings
where severity in ('high', 'critical')
order by risk_score desc, current_observed_at desc;

-- Daily posture regressions and improvements.
select
    event_date,
    scope_key,
    drift_event,
    severity,
    finding_count,
    total_risk_score
from analytics.fct_posture_drift_daily
where drift_event in ('new', 'reopened', 'resolved')
order by event_date desc, scope_key, drift_event, severity;

-- Findings that remained present for the most complete scan boundaries.
with presence as (
    select
        scope_key,
        fingerprint,
        min(scan_completed_at) as first_seen_at,
        max(scan_completed_at) as last_seen_at,
        count(*) as complete_scan_observations,
        any_value(rule_id) as rule_id,
        any_value(resource_urn) as resource_urn
    from analytics.int_scan_finding_presence
    group by 1, 2
)
select *
from presence
order by complete_scan_observations desc, first_seen_at;

-- Operational scan-health watchlist. Errored scans are intentionally non-authoritative for drift.
select
    completed_at,
    scope_key,
    scanner,
    scan_status,
    error_count,
    duration_seconds,
    is_authoritative_for_drift
from analytics.fct_scan_health
where scan_status <> 'complete' or error_count > 0
order by completed_at desc;
