-- Business object: one row per Rhine gauge (its newest known metadata).
select distinct on (station)
    station,
    station_uuid,
    river_km,
    lat,
    lon,
    geom
from {{ ref('stg_water_levels') }}
order by station, measured_at desc
