-- One row per GDELT event, with a readable label and a PostGIS point.
select
    event_id,
    event_date,
    date_added,
    event_code,
    case
        when event_code like '143%' then 'strike_or_boycott'
        when event_code like '144%' then 'blockade'
        when event_code like '145%' then 'violent_protest'
        else 'protest'
    end                                          as event_type,
    goldstein,
    num_mentions,
    avg_tone,
    actor1_name,
    actor2_name,
    place_name,
    country_code,
    lat,
    lon,
    case when lat is not null and lon is not null
         then ST_SetSRID(ST_MakePoint(lon, lat), 4326) end as geom,
    source_url,
    loaded_at
from {{ source('raw', 'gdelt_events') }}
