-- Test data for the integration test: Kaub falling below RheinChem's 100 cm limit,
-- and a fully blocked A61 right on RheinChem's truck route near Koblenz.
INSERT INTO raw.water_levels (station, measured_at, level_cm, payload)
SELECT 'KAUB', now() - make_interval(mins => m), lvl,
       '{"uuid": "test-kaub", "km": 546.2, "latitude": 50.09, "longitude": 7.76}'::jsonb
FROM (VALUES (150, 110), (100, 104), (50, 99), (5, 95)) AS t(m, lvl);

INSERT INTO raw.water_levels (station, measured_at, level_cm, payload)
SELECT 'MAINZ', now() - make_interval(mins => m), 263,
       '{"uuid": "test-mainz", "km": 498.3, "latitude": 50.0, "longitude": 8.27}'::jsonb
FROM (VALUES (60), (5)) AS t(m);

INSERT INTO raw.road_events (road, service, identifier, title, subtitle, is_blocked, is_future,
                             start_ts, lat, lon, payload)
VALUES ('A61', 'closure', 'TEST-A61-1', 'A61 | Koblenz - Mülheim-Kärlich', 'Ludwigshafen -> Köln',
        true, false, now() - interval '1 hour', 50.35, 7.55,
        '{"geometry": {"type": "LineString", "coordinates": [[7.54, 50.34], [7.56, 50.36]]}}'::jsonb);

INSERT INTO raw.ais_messages (source, mmsi, ts, lat, lon, sog, nav_stat, area, payload)
SELECT 'test', 230000000 + n, now() - interval '5 minutes', 60.45, 26.95, 0.1, 1, 'HAMINAKOTKA', '{}'::jsonb
FROM generate_series(1, 8) AS n;
