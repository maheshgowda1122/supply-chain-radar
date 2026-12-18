"""Step 12: the client dashboard. Reads ONLY clean data (marts, core, agent) - never raw tables.

Run locally:   streamlit run src/dashboard/app.py
In Docker:     http://127.0.0.1:8501
"""
import json
import os
from decimal import Decimal

import altair as alt
import pandas as pd
import psycopg
import pydeck as pdk
import streamlit as st
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")

st.set_page_config(page_title="Supply Chain Disruption Radar", page_icon="🛰️", layout="wide")

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
SEVERITY_ICON = {"high": "🔴", "medium": "🟠", "low": "🟡"}
RULE_LABEL = {"low_water": "Low water", "port_congestion": "Port congestion",
              "road_closure": "Road event", "news_event": "Strike / blockade news"}


# ---------------------------------------------------------------- data access ---------------
@st.cache_data(ttl=60, show_spinner=False)          # re-query at most once a minute
def q(sql: str, params: tuple = ()) -> pd.DataFrame:
    with psycopg.connect(DATABASE_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    df = pd.DataFrame(rows)
    for col in df.columns:                           # Postgres NUMERIC arrives as Decimal -> float
        if df[col].map(lambda v: isinstance(v, Decimal)).any():
            df[col] = pd.to_numeric(df[col])
    return df


def safe(sql: str, params: tuple = ()) -> pd.DataFrame:
    """A missing table (step not run yet) shows an empty section instead of crashing the page."""
    try:
        return q(sql, params)
    except psycopg.Error as err:
        st.warning(f"Data not available yet: {str(err).splitlines()[0]}")
        return pd.DataFrame()


# ---------------------------------------------------------------- sidebar --------------------
clients = safe("select client_id, name from core.clients order by name")
if clients.empty:
    st.error("No clients onboarded yet. Run `make onboard` first.")
    st.stop()

with st.sidebar:
    st.title("🛰️ Disruption Radar")
    name = st.selectbox("Client", clients["name"].tolist())
    client_id = clients.loc[clients["name"] == name, "client_id"].iloc[0]
    st.caption(f"`{client_id}`")
    if st.button("🔄 Refresh now"):
        st.cache_data.clear()
    st.caption("Data refreshes automatically every minute when you interact with the page.")

# ---------------------------------------------------------------- client data ----------------
routes = safe("""
    select route_name, mode, key_gauge, low_water_threshold_cm, port_area, max_ships_at_anchor,
           roads, buffer_km, ST_AsGeoJSON(geom) as gj
    from core.client_routes where client_id = %s order by mode, route_name""", (client_id,))
facilities = safe("""
    select name, kind, ST_X(geom) as lon, ST_Y(geom) as lat
    from core.client_facilities where client_id = %s""", (client_id,))
signals = safe("""
    select severity, rule, route_name, subject, value, threshold, status, first_detected,
           last_detected, resolved_at, times_detected, evidence
    from agent.risk_signals where client_id = %s
    order by status, case severity when 'high' then 0 when 'medium' then 1 else 2 end,
             last_detected desc""", (client_id,))
gauges = safe("""
    select station, river_km, latest_cm, trend_cm_per_hour, change_1h_cm, change_24h_cm,
           latest_at, minutes_since_reading, ST_X(geom) as lon, ST_Y(geom) as lat
    from marts.water_level_trends order by river_km""")
road_events = safe("""
    select e.road, e.service, e.status, e.title, e.direction, e.start_ts, e.first_seen,
           min(c.impact) as impact, bool_or(c.affects_trucks) as affects_trucks,
           min(c.summary_en) as summary, min(c.expected_end) as expected_end,
           min(r.route_name) as route_name,
           round(min(ST_Distance(r.geom::geography, e.geom::geography) / 1000)::numeric, 1) as km_from_route,
           ST_X(ST_PointOnSurface(e.geom)) as lon, ST_Y(ST_PointOnSurface(e.geom)) as lat
    from core.client_routes r
    join marts.active_road_events e
      on e.road = any (r.roads)
     and ST_DWithin(r.geom::geography, e.geom::geography, r.buffer_km * 1000)
    left join agent.road_event_classifications c
      on c.road = e.road and c.service = e.service and c.identifier = e.identifier
    where r.client_id = %s and r.mode = 'truck'
    group by e.identifier, e.road, e.service, e.status, e.title, e.direction, e.start_ts,
             e.first_seen, e.geom
    order by case e.status when 'blocked' then 0 when 'active' then 1 else 2 end, km_from_route""",
    (client_id,))

barge = routes[routes["mode"] == "barge"] if not routes.empty else pd.DataFrame()
sea = routes[routes["mode"] == "sea"] if not routes.empty else pd.DataFrame()
port_areas = sea["port_area"].dropna().unique().tolist() if not sea.empty else []

ships = safe("""
    select distinct on (mmsi) mmsi, area, nav_status, sog, lat, lon, ts
    from staging.stg_ais_positions
    where area = any (%s) and ts > now() - interval '30 minutes'
    order by mmsi, ts desc""", (port_areas,)) if port_areas else pd.DataFrame()

news = safe("""
    select n.event_type, n.place_name, n.country_code, n.num_mentions, n.date_added, n.source_url,
           n.lat, n.lon, f.name as near_facility,
           round((ST_Distance(f.geom::geography, n.geom::geography) / 1000)::numeric, 1) as km
    from core.client_facilities f
    join core.clients c using (client_id)
    join staging.stg_news_events n
      on n.geom is not null and n.date_added > now() - interval '7 days'
     and ST_DWithin(f.geom::geography, n.geom::geography, c.news_radius_km * 1000)
    where f.client_id = %s
    order by n.date_added desc""", (client_id,))

open_sig = signals[signals["status"] == "open"] if not signals.empty else pd.DataFrame()

# ---------------------------------------------------------------- header + KPIs --------------
st.title(f"{name}")
st.caption("Live supply-chain risk on your routes · Rhine water levels · Autobahn events · "
           "strike news · port congestion")


def count_sev(sev: str) -> int:
    return int((open_sig["severity"] == sev).sum()) if not open_sig.empty else 0


k1, k2, k3, k4 = st.columns(4)
k1.metric("Open risks", len(open_sig),
          help="Detected by the risk engine, still present in the latest run")
k2.metric("🔴 High / 🟠 Medium", f"{count_sev('high')} / {count_sev('medium')}")

if not barge.empty and not gauges.empty:
    b = barge.iloc[0]
    g = gauges[gauges["station"] == b["key_gauge"]]
    if not g.empty:
        g = g.iloc[0]
        margin = g["latest_cm"] - float(b["low_water_threshold_cm"])
        trend = g["trend_cm_per_hour"]
        k3.metric(f"{b['key_gauge']} water level", f"{g['latest_cm']:.0f} cm",
                  delta=f"{margin:+.0f} cm vs your {b['low_water_threshold_cm']:.0f} cm limit",
                  delta_color="normal" if margin >= 0 else "inverse")
else:
    k3.metric("River", "no barge route")

if port_areas:
    at_anchor = int((ships["nav_status"] == "at_anchor").sum()) if not ships.empty else 0
    limit = int(sea.iloc[0]["max_ships_at_anchor"])
    k4.metric(f"Ships at anchor · {port_areas[0]}", at_anchor,
              delta=f"limit {limit}", delta_color="off")
else:
    blocked = int((road_events["status"] == "blocked").sum()) if not road_events.empty else 0
    k4.metric("Road events on your truck routes", len(road_events),
              delta=f"{blocked} fully blocked", delta_color="inverse" if blocked else "off")

# ---------------------------------------------------------------- tabs -----------------------
t_map, t_risk, t_river, t_road, t_port, t_news, t_health = st.tabs(
    ["🗺️ Live map", "⚠️ Risks", "🌊 River watch", "🛣️ Road watch", "⚓ Port watch",
     "📰 News", "🩺 System health"])

# ---- Live map --------------------------------------------------------------------------------
with t_map:
    layers, all_pts = [], []
    mode_color = {"barge": [30, 110, 220], "truck": [235, 130, 30], "sea": [20, 160, 140]}
    if not routes.empty:
        paths = []
        for _, r in routes.iterrows():
            coords = json.loads(r["gj"])["coordinates"]
            all_pts += coords
            paths.append({"path": coords, "color": mode_color.get(r["mode"], [120, 120, 120]),
                          "label": f"<b>{r['route_name']}</b><br/>mode: {r['mode']}"})
        layers.append(pdk.Layer("PathLayer", paths, get_path="path", get_color="color",
                                width_min_pixels=4, pickable=True))
    if not gauges.empty:
        key = set(barge["key_gauge"]) if not barge.empty else set()
        gdf = gauges.copy()
        gdf["color"] = gdf["station"].apply(lambda s: [200, 30, 30] if s in key else [90, 140, 220])
        gdf["radius"] = gdf["station"].apply(lambda s: 6000 if s in key else 2500)
        gdf["label"] = gdf.apply(lambda r: f"<b>{r['station']}</b> gauge<br/>{r['latest_cm']:.0f} cm, "
                                           f"trend {r['trend_cm_per_hour'] or 0:+.1f} cm/h", axis=1)
        layers.append(pdk.Layer("ScatterplotLayer", gdf[["lon", "lat", "color", "radius", "label"]],
                                get_position="[lon, lat]", get_fill_color="color",
                                get_radius="radius", pickable=True))
    if not road_events.empty:
        rdf = road_events.dropna(subset=["lon", "lat"]).copy()
        status_color = {"blocked": [200, 0, 0], "active": [255, 140, 0], "planned": [180, 180, 180]}
        rdf["color"] = rdf["status"].map(status_color).apply(lambda c: c if isinstance(c, list) else [150, 150, 150])
        rdf["label"] = rdf.apply(lambda r: f"<b>{r['title']}</b><br/>{r['impact'] or r['service']} · "
                                           f"{r['status']}<br/>{r['summary'] or r['direction'] or ''}", axis=1)
        layers.append(pdk.Layer("ScatterplotLayer", rdf[["lon", "lat", "color", "label"]],
                                get_position="[lon, lat]", get_fill_color="color",
                                get_radius=2500, radius_min_pixels=5, pickable=True))
    if not ships.empty:
        sdf = ships.copy()
        sdf["color"] = sdf["nav_status"].map({"at_anchor": [220, 40, 40], "moored": [120, 120, 120]}) \
            .apply(lambda c: c if isinstance(c, list) else [30, 170, 90])
        sdf["label"] = sdf.apply(lambda r: f"<b>Ship {r['mmsi']}</b><br/>{r['nav_status']}, "
                                           f"{r['sog'] or 0:.1f} kn · {r['area']}", axis=1)
        layers.append(pdk.Layer("ScatterplotLayer", sdf[["lon", "lat", "color", "label"]],
                                get_position="[lon, lat]", get_fill_color="color",
                                get_radius=400, radius_min_pixels=3, pickable=True))
    if not news.empty:
        ndf = news.dropna(subset=["lon", "lat"]).copy()
        ndf["label"] = ndf.apply(lambda r: f"<b>{r['event_type']}</b><br/>{r['place_name']}"
                                           f"<br/>{r['km']} km from {r['near_facility']}", axis=1)
        layers.append(pdk.Layer("ScatterplotLayer", ndf[["lon", "lat", "label"]],
                                get_position="[lon, lat]", get_fill_color=[240, 200, 0],
                                get_radius=4000, radius_min_pixels=6, pickable=True))
    if not facilities.empty:
        fdf = facilities.copy()
        all_pts += fdf[["lon", "lat"]].values.tolist()
        fdf["label"] = fdf.apply(lambda r: f"<b>{r['name']}</b><br/>{r['kind']}", axis=1)
        layers.append(pdk.Layer("ScatterplotLayer", fdf[["lon", "lat", "label"]],
                                get_position="[lon, lat]", get_fill_color=[110, 60, 200],
                                get_radius=5000, radius_min_pixels=7, pickable=True))

    lon = sum(p[0] for p in all_pts) / len(all_pts) if all_pts else 9.0
    lat = sum(p[1] for p in all_pts) / len(all_pts) if all_pts else 51.0
    st.pydeck_chart(pdk.Deck(layers=layers,
                             initial_view_state=pdk.ViewState(longitude=lon, latitude=lat, zoom=5),
                             tooltip={"html": "{label}"}),
                    width="stretch", height=560)
    st.caption("🟦 barge route · 🟧 truck route · 🟩 sea route · 🔴 key gauge · 🔵 other gauges · "
               "🟠 road event · 🟣 your sites · 🟡 strike news · ships: red = at anchor, grey = moored, "
               "green = moving")

# ---- Risks -----------------------------------------------------------------------------------
def give_feedback(alert_id: int, useful: bool):
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("insert into agent.alert_feedback (alert_id, useful, source) values (%s, %s, 'dashboard')",
                     (alert_id, useful))
    st.cache_data.clear()


def decide(alert_id: int, status: str):
    """Human-in-the-loop: the ONLY write the dashboard does."""
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("""update agent.alerts set status = %s, decided_at = now(), decided_by = 'dashboard'
                        where id = %s and status = 'pending_approval'""", (status, alert_id))
    st.cache_data.clear()


with t_risk:
    alerts = safe("""
        select a.id, a.severity, a.title, a.what_happened, a.impact_on_client, a.recommended_action,
               a.evidence_points, a.generated_by, a.model, a.status, a.created_at, a.decided_at,
               s.status as signal_status,
               (select string_agg(d.channel || ' ' || d.status, ', ' order by d.channel)
                from agent.alert_deliveries d where d.alert_id = a.id) as deliveries,
               (select f.useful from agent.alert_feedback f where f.alert_id = a.id
                order by f.created_at desc limit 1) as feedback
        from agent.alerts a join agent.risk_signals s on s.id = a.signal_id
        where a.client_id = %s order by a.created_at desc limit 20""", (client_id,))
    st.subheader("Alerts")
    st.caption("Written by the agent (local LLM, with a template fallback). The rules decide the severity; "
               "HIGH alerts wait for human approval before they are sent.")
    if alerts.empty:
        st.info("No alerts yet. The agent writes one for every new HIGH or MEDIUM risk.")
    for _, a in alerts.iterrows():
        badge = {"pending_approval": "⏳ waiting for approval", "approved": "✅ approved",
                 "rejected": "🚫 rejected", "sent": "📤 sent"}.get(a["status"], a["status"])
        resolved = " · risk resolved since" if a["signal_status"] == "resolved" else ""
        with st.container(border=True):
            st.markdown(f"{SEVERITY_ICON.get(a['severity'], '')} **{a['title']}**  \n"
                        f"<small>{badge} · {pd.Timestamp(a['created_at']):%d %b %H:%M} · "
                        f"by {a['generated_by']}{' (' + a['model'] + ')' if isinstance(a['model'], str) else ''}{resolved}</small>",
                        unsafe_allow_html=True)
            st.write(a["what_happened"])
            st.write(f"**Impact:** {a['impact_on_client']}")
            st.write(f"**Recommended action:** {a['recommended_action']}")
            ev = a["evidence_points"] if isinstance(a["evidence_points"], list) else []
            if ev:
                st.caption("Evidence: " + " · ".join(ev))
            if isinstance(a["deliveries"], str):
                st.caption(f"Delivery: {a['deliveries']}")
            if a["status"] in ("approved", "sent"):
                if isinstance(a["feedback"], bool) or a["feedback"] in (0, 1):
                    st.caption("Your feedback: " + ("👍 useful" if a["feedback"] else "👎 not useful"))
                else:
                    f1, f2, _ = st.columns([1, 1, 4])
                    if f1.button("👍 Useful", key=f"up{a['id']}"):
                        give_feedback(int(a["id"]), True)
                        st.rerun()
                    if f2.button("👎 Not useful", key=f"down{a['id']}"):
                        give_feedback(int(a["id"]), False)
                        st.rerun()
            if a["status"] == "pending_approval":
                b1, b2, _ = st.columns([1, 1, 4])
                if b1.button("Approve", key=f"ok{a['id']}", type="primary"):
                    decide(int(a["id"]), "approved")
                    st.rerun()
                if b2.button("Reject", key=f"no{a['id']}"):
                    decide(int(a["id"]), "rejected")
                    st.rerun()

    st.subheader("Open risks")
    st.caption("Detected by transparent rules (no AI).")
    if open_sig.empty:
        st.success("No open risks on your routes right now. ✅")
    else:
        for _, s in open_sig.iterrows():
            ev = s["evidence"] if isinstance(s["evidence"], dict) else {}
            what = ev.get("summary") or ev.get("title") or ev.get("gauge") or ev.get("port_area") or ev.get("place") or s["subject"]
            head = (f"{SEVERITY_ICON.get(s['severity'], '')} **{s['severity'].upper()}** · "
                    f"{RULE_LABEL.get(s['rule'], s['rule'])} · {what}")
            with st.expander(head, expanded=s["severity"] == "high"):
                c1, c2, c3 = st.columns(3)
                c1.write(f"**Route:** {s['route_name'] or 'site-based'}")
                c2.write(f"**First detected:** {pd.Timestamp(s['first_detected']):%d %b %H:%M}")
                c3.write(f"**Seen in {s['times_detected']} runs**")
                st.json(ev, expanded=False)
    resolved = signals[signals["status"] == "resolved"] if not signals.empty else pd.DataFrame()
    if not resolved.empty:
        st.subheader("Recently resolved")
        st.dataframe(resolved[["severity", "rule", "subject", "first_detected", "resolved_at"]]
                     .head(20), width="stretch", hide_index=True)

# ---- River watch -----------------------------------------------------------------------------
with t_river:
    if barge.empty:
        st.info("This client has no barge route.")
    hours = st.slider("Show last … hours", 6, 168, 48, step=6)
    for _, b in barge.iterrows():
        st.subheader(f"{b['key_gauge']} · {b['route_name']}")
        hist = safe("""select measured_at, level_cm from staging.stg_water_levels
                       where station = %s and measured_at > now() - make_interval(hours => %s)
                       order by measured_at""", (b["key_gauge"], hours))
        if hist.empty:
            st.info("No readings yet.")
            continue
        hist["level_cm"] = hist["level_cm"].astype(float)
        thr = float(b["low_water_threshold_cm"])
        line = alt.Chart(hist).mark_line(point=False).encode(
            x=alt.X("measured_at:T", title=None),
            y=alt.Y("level_cm:Q", title="Water level (cm)",
                    scale=alt.Scale(zero=False, domainMin=min(hist["level_cm"].min(), thr) - 20)),
            tooltip=["measured_at:T", "level_cm:Q"])
        rule = alt.Chart(pd.DataFrame({"y": [thr]})).mark_rule(color="red", strokeDash=[6, 4]).encode(y="y:Q")
        label = alt.Chart(pd.DataFrame({"y": [thr], "t": [f"your limit {thr:.0f} cm"]})).mark_text(
            align="left", dx=5, dy=-6, color="red").encode(y="y:Q", text="t:N", x=alt.value(0))
        st.altair_chart(line + rule + label, width="stretch")
    st.subheader("All Rhine gauges (upstream → downstream)")
    if not gauges.empty:
        st.dataframe(gauges[["station", "river_km", "latest_cm", "change_1h_cm", "change_24h_cm",
                             "trend_cm_per_hour", "minutes_since_reading"]],
                     width="stretch", hide_index=True)

# ---- Road watch ------------------------------------------------------------------------------
with t_road:
    st.subheader("Autobahn events on your truck routes")
    if road_events.empty:
        st.success("No closures or warnings near your truck routes. ✅")
    else:
        view = road_events[["impact", "summary", "road", "direction", "km_from_route",
                            "affects_trucks", "expected_end", "status", "route_name", "title"]]
        st.caption("impact + summary are written by a local LLM (Llama 3.1) from the German "
                   "Autobahn text; everything else comes straight from the API.")
        st.dataframe(view, width="stretch", hide_index=True)

# ---- Port watch ------------------------------------------------------------------------------
with t_port:
    if not port_areas:
        st.info("This client has no sea route.")
    for _, srow in sea.iterrows():
        area, limit = srow["port_area"], int(srow["max_ships_at_anchor"])
        st.subheader(f"{area} · ships waiting at anchor per hour")
        hourly = safe("""select hour, ships_at_anchor, ships_moored, ships_seen
                         from marts.port_congestion_hourly
                         where area = %s and hour > now() - interval '48 hours' order by hour""", (area,))
        if hourly.empty:
            st.info("No hourly data yet (dbt builds it every 15 min).")
            continue
        bars = alt.Chart(hourly).mark_bar().encode(
            x=alt.X("hour:T", title=None), y=alt.Y("ships_at_anchor:Q", title="Ships at anchor"),
            tooltip=["hour:T", "ships_at_anchor:Q", "ships_moored:Q", "ships_seen:Q"])
        lim = alt.Chart(pd.DataFrame({"y": [limit]})).mark_rule(color="red", strokeDash=[6, 4]).encode(y="y:Q")
        st.altair_chart(bars + lim, width="stretch")
        st.caption(f"Red line = your limit ({limit} ships). Data: Digitraffic AIS, live stream.")

# ---- News ------------------------------------------------------------------------------------
with t_news:
    st.subheader("Strikes, blockades and protests near your sites (last 7 days)")
    if news.empty:
        st.success("No relevant events reported near your sites. ✅")
    else:
        st.dataframe(news[["date_added", "event_type", "place_name", "country_code", "near_facility",
                           "km", "num_mentions", "source_url"]],
                     width="stretch", hide_index=True,
                     column_config={"source_url": st.column_config.LinkColumn("article")})

# ---- System health ---------------------------------------------------------------------------
with t_health:
    st.subheader("Data freshness")
    health = safe("""
        select 'Rhine water levels' as source, count(*) as rows, max(loaded_at) as last_saved,
               round(extract(epoch from now() - max(loaded_at)) / 60) as minutes_ago, 45 as limit_min
        from raw.water_levels
        union all
        select 'Autobahn events', count(*), max(last_seen),
               round(extract(epoch from now() - max(last_seen)) / 60), 30 from raw.road_events
        union all
        select 'GDELT news', count(*), max(loaded_at),
               round(extract(epoch from now() - max(loaded_at)) / 60), null from raw.gdelt_events
        union all
        select 'AIS ships (stream)', count(*), max(loaded_at),
               round(extract(epoch from now() - max(loaded_at)) / 60), 5 from raw.ais_messages""")
    if not health.empty:
        def status(r):
            if pd.isna(r["limit_min"]):
                return "ℹ️ rare events"
            if pd.isna(r["minutes_ago"]):
                return "❌ no data"
            return "✅ fresh" if r["minutes_ago"] <= r["limit_min"] else "⚠️ stale"
        health["status"] = health.apply(status, axis=1)
        st.dataframe(health[["status", "source", "rows", "last_saved", "minutes_ago"]],
                     width="stretch", hide_index=True)
    size = safe("select pg_size_pretty(pg_database_size('radar')) as size")
    if not size.empty:
        st.metric("Database size", size.iloc[0]["size"])
    st.subheader("LLM usage")
    llm = safe("""select model, count(*) as calls, round(avg(duration_ms)) as avg_ms,
                         sum(input_tokens) as tokens_in, sum(output_tokens) as tokens_out,
                         sum((not ok)::int) as failures, sum(cost_usd) as cost_usd
                  from agent.llm_calls group by model""")
    if not llm.empty:
        st.dataframe(llm, width="stretch", hide_index=True)
        st.caption("Local model via Ollama: cost is 0 €.")
    st.subheader("Alert quality (client feedback)")
    fb = safe("""select count(*) as alerts,
                        count(f.alert_id) as with_feedback,
                        round(100.0 * avg(case when f.useful then 1 else 0 end)
                              filter (where f.alert_id is not null)) as pct_useful
                 from agent.alerts a
                 left join lateral (select alert_id, useful from agent.alert_feedback x
                                    where x.alert_id = a.id order by created_at desc limit 1) f on true""")
    if not fb.empty:
        st.dataframe(fb, width="stretch", hide_index=True)
        st.caption("The FDE question: do clients actually find the alerts useful?")
