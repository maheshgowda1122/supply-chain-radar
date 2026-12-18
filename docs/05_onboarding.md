# 05 · Onboarding a new client in 30 minutes

The product never changes per client – only one YAML file does.

1. **Copy a template** (5 min): `cp clients/rheinchem_demo.yaml clients/<client_id>.yaml`
2. **Fill it in** (15 min):
   - `client_id` (lowercase slug), `name`
   - `alerts.channels`: any of `ntfy`, `teams`, `email`, `api`; `news_radius_km`
   - `facilities`: name, kind (`plant|terminal|warehouse|port`), lon/lat
   - `routes` – each transport mode needs the settings its rule uses:

     | mode | required |
     |---|---|
     | `barge` | `key_gauge` (e.g. KAUB), `low_water_threshold_cm` |
     | `truck` | `roads` (e.g. `[A61, A1]`), `buffer_km` |
     | `sea` | `port_area` (HELSINKI / HAMINAKOTKA / TURKU), `max_ships_at_anchor` |
   - `waypoints`: `[lon, lat]` points along the route – draw the line on geojson.io and copy the coordinates.
3. **Load it** (1 min): `make onboard` – an invalid file is rejected with a clear message and nothing is written.
4. **Verify** (5 min): `make risk`, then dashboard → choose the client → check the map shows the routes.
5. **Delivery** (5 min): ntfy topic / Teams webhook in `.env`, then `docker compose up -d`.

CI validates every file in `clients/` on each pull request (`tests/test_onboarding.py`).
