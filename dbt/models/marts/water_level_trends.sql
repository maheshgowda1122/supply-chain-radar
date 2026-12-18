-- ANSWER: for every gauge - where is the water now, and which way is it going?
with latest as (
    select distinct on (station) station, measured_at, level_cm
    from {{ ref('stg_water_levels') }}
    order by station, measured_at desc
),
slope as (
    -- linear trend over the last 3 hours, in cm per hour (negative = falling)
    select station,
           regr_slope(level_cm, extract(epoch from measured_at) / 3600.0) as cm_per_hour,
           count(*) as readings_3h
    from {{ ref('stg_water_levels') }}
    where measured_at > now() - interval '3 hours'
    group by station
)
select
    g.station,
    g.river_km,
    g.geom,
    l.measured_at                                         as latest_at,
    l.level_cm                                            as latest_cm,
    ago1.level_cm                                         as level_1h_ago_cm,
    ago24.level_cm                                        as level_24h_ago_cm,
    l.level_cm - ago1.level_cm                            as change_1h_cm,
    l.level_cm - ago24.level_cm                           as change_24h_cm,
    round(s.cm_per_hour::numeric, 2)                      as trend_cm_per_hour,
    s.readings_3h,
    round(extract(epoch from now() - l.measured_at) / 60) as minutes_since_reading
from {{ ref('gauges') }} g
join latest l using (station)
left join slope s using (station)
-- the reading closest to (but not after) 1h / 24h before the latest one
left join lateral (
    select level_cm from {{ ref('stg_water_levels') }} w
    where w.station = l.station and w.measured_at <= l.measured_at - interval '1 hour'
    order by w.measured_at desc limit 1
) ago1 on true
left join lateral (
    select level_cm from {{ ref('stg_water_levels') }} w
    where w.station = l.station and w.measured_at <= l.measured_at - interval '24 hours'
    order by w.measured_at desc limit 1
) ago24 on true
