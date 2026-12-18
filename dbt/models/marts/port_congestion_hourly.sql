-- ANSWER: per port area and hour - how many ships were there, and how many were waiting?
-- "Waiting" = reported at anchor. Moored ships are already being served at a berth.
select
    area,
    date_trunc('hour', ts)                                          as hour,
    count(distinct mmsi)                                            as ships_seen,
    count(distinct mmsi) filter (where nav_status = 'at_anchor')    as ships_at_anchor,
    count(distinct mmsi) filter (where nav_status = 'moored')       as ships_moored,
    count(distinct mmsi) filter (where sog < 0.5
                                   and nav_status <> 'moored')      as ships_stopped_not_moored
from {{ ref('stg_ais_positions') }}
group by area, date_trunc('hour', ts)
