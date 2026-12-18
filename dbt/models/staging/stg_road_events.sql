-- One row per Autobahn event, with a point AND (when available) the closure's line on the map.
select
    road,
    service,
    identifier,
    title,
    nullif(subtitle, '')                         as direction,
    coalesce(is_blocked, false)                  as is_blocked,
    coalesce(is_future, false)                   as is_future,
    start_ts,
    lat,
    lon,
    case when lat is not null and lon is not null
         then ST_SetSRID(ST_MakePoint(lon, lat), 4326) end            as geom_point,
    case when payload -> 'geometry' ->> 'type' = 'LineString'
         then ST_SetSRID(ST_GeomFromGeoJSON(payload ->> 'geometry'), 4326) end as geom_line,
    first_seen,
    last_seen,
    -- still in the API? (flow runs every 10 min, so 30 min = missed 3 runs)
    last_seen > now() - interval '30 minutes'    as is_current
from {{ source('raw', 'road_events') }}
