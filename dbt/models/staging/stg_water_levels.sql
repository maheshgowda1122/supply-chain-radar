-- One row per gauge reading, typed, with the gauge's location as a PostGIS point.
select
    station,
    payload ->> 'uuid'                          as station_uuid,
    (payload ->> 'km')::numeric                 as river_km,
    measured_at,
    level_cm,
    (payload ->> 'latitude')::double precision  as lat,
    (payload ->> 'longitude')::double precision as lon,
    ST_SetSRID(ST_MakePoint(
        (payload ->> 'longitude')::double precision,
        (payload ->> 'latitude')::double precision), 4326) as geom,
    loaded_at
from {{ source('raw', 'water_levels') }}
where level_cm is not null
