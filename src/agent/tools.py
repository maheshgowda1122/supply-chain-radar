"""Step 11: the agent's tools - normal Python functions running READ-ONLY SQL.

They connect as the database user `radar_agent`, which can only SELECT. Even a buggy or
manipulated query cannot change or delete data. (Guardrail #1)
"""
import os

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()
AGENT_DB_URL = os.getenv("AGENT_DATABASE_URL",
                         "postgresql://radar_agent:agent_readonly@localhost:5432/radar")


def _rows(sql: str, params: tuple = ()) -> list[dict]:
    with psycopg.connect(AGENT_DB_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("set transaction read only")             # belt and braces
        cur.execute(sql, params)
        return cur.fetchall()


def get_client_routes(client_id: str) -> list[dict]:
    """The client's routes and their thresholds."""
    return _rows("""select route_name, mode, key_gauge, low_water_threshold_cm, port_area,
                           max_ships_at_anchor, roads, buffer_km
                    from core.client_routes where client_id = %s""", (client_id,))


def get_water_level_trend(gauge: str) -> dict:
    """Latest level, 24h min/max, trend and an hourly series for one gauge."""
    latest = _rows("""select station, latest_cm, latest_at, trend_cm_per_hour, change_1h_cm, change_24h_cm
                      from marts.water_level_trends where station = %s""", (gauge,))
    hourly = _rows("""select date_trunc('hour', measured_at) as hour, round(avg(level_cm)) as level_cm
                      from staging.stg_water_levels
                      where station = %s and measured_at > now() - interval '24 hours'
                      group by 1 order by 1""", (gauge,))
    span = _rows("""select min(level_cm) as min_24h_cm, max(level_cm) as max_24h_cm
                    from staging.stg_water_levels
                    where station = %s and measured_at > now() - interval '24 hours'""", (gauge,))
    return {"latest": latest[0] if latest else None, "last_24h": span[0] if span else None,
            "hourly": hourly[-12:]}


def get_port_congestion(area: str) -> list[dict]:
    """Ships at anchor / moored per hour for the last 12 hours."""
    return _rows("""select hour, ships_at_anchor, ships_moored, ships_seen
                    from marts.port_congestion_hourly
                    where area = %s and hour > now() - interval '12 hours' order by hour""", (area,))


def get_road_events(client_id: str) -> list[dict]:
    """Current Autobahn events near the client's truck routes, with the LLM classification."""
    return _rows("""
        select distinct on (e.identifier) e.road, e.status, e.direction, c.impact, c.affects_trucks,
               c.summary_en, c.expected_end,
               round((ST_Distance(r.geom::geography, e.geom::geography) / 1000)::numeric, 1) as km_from_route
        from core.client_routes r
        join marts.active_road_events e
          on e.road = any (r.roads)
         and ST_DWithin(r.geom::geography, e.geom::geography, r.buffer_km * 1000)
        left join agent.road_event_classifications c
          on c.road = e.road and c.service = e.service and c.identifier = e.identifier
        where r.client_id = %s and r.mode = 'truck'
        order by e.identifier, km_from_route limit 15""", (client_id,))


def search_news(client_id: str) -> list[dict]:
    """Strikes / blockades / protests near the client's sites in the last 48 hours."""
    return _rows("""
        select n.event_type, n.place_name, n.country_code, n.num_mentions, n.date_added,
               f.name as near_facility,
               round((ST_Distance(f.geom::geography, n.geom::geography) / 1000)::numeric, 1) as km
        from core.client_facilities f
        join core.clients c using (client_id)
        join staging.stg_news_events n
          on n.geom is not null and n.date_added > now() - interval '48 hours'
         and ST_DWithin(f.geom::geography, n.geom::geography, c.news_radius_km * 1000)
        where f.client_id = %s order by n.date_added desc limit 10""", (client_id,))


# Which tools to use for which kind of signal. Chosen by code, not by the LLM:
# small local models pick tools unreliably, and this keeps every alert reproducible.
TOOLS_FOR_RULE = {
    "low_water":       ["routes", "water", "roads", "news"],   # roads = is the truck fallback open?
    "road_closure":    ["routes", "roads", "news"],
    "port_congestion": ["routes", "port", "news"],
    "news_event":      ["routes", "news", "roads"],
}
