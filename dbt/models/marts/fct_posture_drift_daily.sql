select
    cast(event_at as date) as event_date,
    scope_key,
    provider,
    severity,
    drift_event,
    count(*) as finding_count,
    sum(risk_score) as total_risk_score,
    count(distinct fingerprint) as distinct_finding_count
from {{ ref('int_finding_drift_events') }}
group by 1, 2, 3, 4, 5
