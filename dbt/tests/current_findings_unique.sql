select
    scope_key,
    fingerprint,
    count(*) as duplicate_count
from {{ ref('fct_current_findings') }}
group by 1, 2
having count(*) > 1
