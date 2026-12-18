-- Custom test: a test FAILS if this query returns any rows.
select station, measured_at, count(*)
from {{ ref('stg_water_levels') }}
group by station, measured_at
having count(*) > 1
