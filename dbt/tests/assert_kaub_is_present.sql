-- The risk engine depends on Kaub. Fail loudly if it disappears.
select 'KAUB missing' as problem
where not exists (select 1 from {{ ref('gauges') }} where station = 'KAUB')
