-- ANSWER: which Autobahn closures / warnings exist right now (or are planned)?
select
    road,
    service,
    identifier,
    title,
    direction,
    is_blocked,
    is_future,
    start_ts,
    case
        when is_blocked then 'blocked'
        when is_future  then 'planned'
        else 'active'
    end                               as status,
    coalesce(geom_line, geom_point)   as geom,   -- the line if we have it, else the point
    first_seen,
    last_seen
from {{ ref('stg_road_events') }}
where is_current
