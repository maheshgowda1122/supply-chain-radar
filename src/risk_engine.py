"""Step 9: the risk engine - rules that detect problems on each client's routes. No AI here.

Every rule is ONE SQL query over the marts + client config. Each returns rows with the same columns:
    client_id, route_name, rule, subject, severity, value, threshold, evidence (json)
Then Python keeps a lifecycle per problem:
    new          -> INSERT as 'open'
    still there  -> UPDATE last_detected, value, severity, evidence
    gone         -> mark 'resolved'
Run once by hand:  python -m src.risk_engine
"""
import os
from collections import Counter

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")

RULES: dict[str, str] = {}

# ---- Rule 1: LOW WATER --------------------------------------------------------------------
# high   = key gauge is already below the client's threshold
# medium = still above, but at the current 3h trend it will be below within 24 hours
RULES["low_water"] = """
select r.client_id, r.route_name, 'low_water' as rule, t.station as subject,
       case when t.latest_cm < r.low_water_threshold_cm then 'high' else 'medium' end as severity,
       t.latest_cm as value,
       r.low_water_threshold_cm as threshold,
       jsonb_build_object(
           'gauge', t.station, 'latest_cm', t.latest_cm, 'latest_at', t.latest_at,
           'threshold_cm', r.low_water_threshold_cm,
           'trend_cm_per_hour', t.trend_cm_per_hour,
           'change_24h_cm', t.change_24h_cm,
           'projected_24h_cm', round(t.latest_cm + 24 * coalesce(t.trend_cm_per_hour, 0), 0)
       ) as evidence
from core.client_routes r
join marts.water_level_trends t on t.station = r.key_gauge
where r.mode = 'barge'
  and (   t.latest_cm < r.low_water_threshold_cm
       or (t.trend_cm_per_hour < 0
           and t.latest_cm + 24 * t.trend_cm_per_hour < r.low_water_threshold_cm))
"""

# ---- Rule 2: PORT CONGESTION ---------------------------------------------------------------
# ships reporting "at anchor" in the port area during the last hour vs the client's limit
# high = more than 1.5x the limit
RULES["port_congestion"] = """
with waiting as (
    select area, count(distinct mmsi) as at_anchor,
           (array_agg(distinct mmsi))[1:10] as sample_mmsi
    from staging.stg_ais_positions
    where ts > now() - interval '1 hour' and nav_status = 'at_anchor'
    group by area
)
select r.client_id, r.route_name, 'port_congestion' as rule, r.port_area as subject,
       case when w.at_anchor > 1.5 * r.max_ships_at_anchor then 'high' else 'medium' end as severity,
       w.at_anchor as value,
       r.max_ships_at_anchor as threshold,
       jsonb_build_object(
           'port_area', r.port_area, 'ships_at_anchor_last_hour', w.at_anchor,
           'limit', r.max_ships_at_anchor, 'sample_mmsi', w.sample_mmsi
       ) as evidence
from core.client_routes r
join waiting w on w.area = r.port_area
where r.mode = 'sea' and w.at_anchor > r.max_ships_at_anchor
"""

# ---- Rule 3: ROAD CLOSURE ------------------------------------------------------------------
# An Autobahn event on one of the route's roads, within buffer_km of the route LINE.
# Severity uses the LLM classification (Step 10) when available, else the API flags:
#   high   = full closure affecting trucks (or the API says blocked)
#   medium = traffic jam, a full closure starting within 24 h, or a lane reduction that is new (< 7 days)
#   low    = long-known lane reductions, ramp closures, other, or planned within 24 h
RULES["road_closure"] = """
select r.client_id, r.route_name, 'road_closure' as rule, e.identifier as subject,
       case
           when e.status = 'blocked'                                            then 'high'
           when c.impact = 'full_closure' and c.affects_trucks
                and e.status = 'active'                                         then 'high'
           when c.impact = 'full_closure' and c.affects_trucks
                and e.status = 'planned'
                and e.start_ts < now() + interval '24 hours'                    then 'medium'
           when c.impact = 'traffic_jam'                                        then 'medium'
           when c.impact in ('ramp_closure', 'other')                           then 'low'
           when c.impact is null and e.service = 'warning'                      then 'medium'
           when e.status = 'active'
                and coalesce(e.start_ts, e.first_seen) > now() - interval '7 days' then 'medium'
           else 'low'
       end as severity,
       round((ST_Distance(r.geom::geography, e.geom::geography) / 1000)::numeric, 1) as value,
       r.buffer_km as threshold,
       jsonb_build_object(
           'road', e.road, 'type', e.service, 'status', e.status, 'title', e.title,
           'direction', e.direction, 'start', e.start_ts,
           'distance_to_route_km', round((ST_Distance(r.geom::geography, e.geom::geography) / 1000)::numeric, 1),
           'impact', c.impact, 'affects_trucks', c.affects_trucks,
           'expected_end', c.expected_end, 'summary', c.summary_en
       ) as evidence
from core.client_routes r
join marts.active_road_events e
  on e.road = any (r.roads)
 and ST_DWithin(r.geom::geography, e.geom::geography, r.buffer_km * 1000)
left join agent.road_event_classifications c
  on c.road = e.road and c.service = e.service and c.identifier = e.identifier
where r.mode = 'truck'
  and (e.status in ('blocked', 'active')
       or (e.status = 'planned' and e.start_ts < now() + interval '24 hours'))
"""

# ---- Rule 4: NEWS EVENT (strikes, blockades) near a client site ----------------------------
# GDELT event in the last 48 h within the client's news_radius_km of any facility
RULES["news_event"] = """
select f.client_id, null::text as route_name, 'news_event' as rule, n.event_id::text as subject,
       case when n.event_type in ('strike_or_boycott', 'blockade') then 'medium' else 'low' end as severity,
       round((ST_Distance(f.geom::geography, n.geom::geography) / 1000)::numeric, 1) as value,
       c.news_radius_km as threshold,
       jsonb_build_object(
           'event_type', n.event_type, 'place', n.place_name, 'country', n.country_code,
           'near_facility', f.name,
           'distance_km', round((ST_Distance(f.geom::geography, n.geom::geography) / 1000)::numeric, 1),
           'mentions', n.num_mentions, 'source_url', n.source_url, 'reported_at', n.date_added
       ) as evidence
from core.client_facilities f
join core.clients c using (client_id)
join staging.stg_news_events n
  on n.geom is not null
 and n.date_added > now() - interval '48 hours'
 and ST_DWithin(f.geom::geography, n.geom::geography, c.news_radius_km * 1000)
"""

UPSERT_SQL = """
insert into agent.risk_signals
    (signal_key, client_id, route_name, rule, subject, severity, value, threshold, evidence)
values (%(signal_key)s, %(client_id)s, %(route_name)s, %(rule)s, %(subject)s, %(severity)s,
        %(value)s, %(threshold)s, %(evidence)s)
on conflict (signal_key) do update set
    severity       = excluded.severity,
    value          = excluded.value,
    threshold      = excluded.threshold,
    evidence       = excluded.evidence,
    last_detected  = now(),
    times_detected = agent.risk_signals.times_detected + 1,
    -- a problem that comes back after being resolved is open again
    status         = 'open',
    resolved_at    = null,
    first_detected = case when agent.risk_signals.status = 'resolved'
                          then now() else agent.risk_signals.first_detected end
returning (xmax = 0) as is_new
"""

RESOLVE_SQL = """
update agent.risk_signals
set status = 'resolved', resolved_at = now()
where status = 'open' and not (signal_key = any (%s))
returning signal_key
"""


def detect(conn) -> list[dict]:
    """Run every rule; one failing rule must not stop the others."""
    found = []
    for name, sql in RULES.items():
        try:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql)
                rows = cur.fetchall()
            conn.commit()
        except psycopg.Error as err:
            conn.rollback()
            print(f"Rule {name} FAILED: {err}")
            raise
        for r in rows:
            r["signal_key"] = "|".join([r["client_id"], r["route_name"] or "-", r["rule"], r["subject"]])
            r["evidence"] = Jsonb(r["evidence"])
            found.append(r)
    return found


def run() -> dict:
    with psycopg.connect(DATABASE_URL) as conn:
        found = detect(conn)
        new = updated = 0
        with conn.transaction(), conn.cursor() as cur:
            for s in found:
                cur.execute(UPSERT_SQL, s)
                if cur.fetchone()[0]:
                    new += 1
                else:
                    updated += 1
            cur.execute(RESOLVE_SQL, ([s["signal_key"] for s in found],))
            resolved = [r[0] for r in cur.fetchall()]
    by_rule = Counter(s["rule"] for s in found)
    return {"open": len(found), "new": new, "still_open": updated,
            "resolved": len(resolved), "by_rule": dict(by_rule), "signals": found}


if __name__ == "__main__":
    result = run()
    print(f"Open signals: {result['open']}  (new {result['new']}, still open {result['still_open']}, "
          f"resolved now {result['resolved']})  by rule: {result['by_rule'] or '-'}")
    for s in result["signals"]:
        ev = s["evidence"].obj                      # the json behind the signal
        what = ev.get("summary") or ev.get("title") or ev.get("gauge") or ev.get("port_area") or ev.get("place") or s["subject"]
        extra = f" ({ev.get('impact') or ev.get('type')})" if s["rule"] == "road_closure" else ""
        print(f"  [{s['severity'].upper():<6}] {s['client_id']:<15} {s['rule']:<16} "
              f"{str(what)[:70]:<70}{extra}  value={s['value']} threshold={s['threshold']}")
