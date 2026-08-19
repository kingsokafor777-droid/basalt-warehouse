with resolved as (
    select *
    from {{ ref('int_finding_drift_events') }}
    where drift_event = 'resolved'
),

prior_presence as (
    select
        resolved.scope_key,
        resolved.fingerprint,
        resolved.scan_sequence,
        count(presence.fingerprint) as prior_observation_count
    from resolved
    left join {{ ref('int_scan_finding_presence') }} as presence
        on resolved.scope_key = presence.scope_key
        and resolved.fingerprint = presence.fingerprint
        and presence.scan_sequence < resolved.scan_sequence
    group by 1, 2, 3
)

select
    scope_key,
    fingerprint,
    scan_sequence
from prior_presence
where prior_observation_count = 0
