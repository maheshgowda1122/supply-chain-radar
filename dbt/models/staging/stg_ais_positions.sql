-- One row per kept ship position, with a readable navigation status and a PostGIS point.
select
    source,
    mmsi,
    ts,
    lat,
    lon,
    sog,
    cog,
    heading,
    nav_stat,
    case nav_stat
        when 0 then 'under_way'
        when 1 then 'at_anchor'
        when 5 then 'moored'
        when 8 then 'sailing'
        else 'other'
    end                                              as nav_status,
    area,
    ST_SetSRID(ST_MakePoint(lon, lat), 4326)         as geom,
    loaded_at
from {{ source('raw', 'ais_messages') }}
