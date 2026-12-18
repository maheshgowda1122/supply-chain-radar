-- Step 8: who the system works for. Filled from clients/*.yaml by `make onboard`.
CREATE TABLE IF NOT EXISTS core.clients (
    client_id       TEXT PRIMARY KEY,            -- short slug, e.g. rheinchem_demo
    name            TEXT NOT NULL,
    alert_channels  TEXT[] NOT NULL,             -- e.g. {teams,email}
    news_radius_km  NUMERIC NOT NULL,            -- rule 4: strikes within X km of a site
    config          JSONB NOT NULL,              -- the full YAML, for reference
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS core.client_routes (
    id                    BIGSERIAL PRIMARY KEY,
    client_id             TEXT NOT NULL REFERENCES core.clients ON DELETE CASCADE,
    route_name            TEXT NOT NULL,
    mode                  TEXT NOT NULL,          -- barge | truck | sea
    key_gauge             TEXT,                   -- rule 1 (barge): e.g. KAUB
    low_water_threshold_cm NUMERIC,               -- rule 1: below this = risk
    port_area             TEXT,                   -- rule 2 (sea): e.g. HAMINAKOTKA
    max_ships_at_anchor   INTEGER,                -- rule 2: above this = congestion
    roads                 TEXT[],                 -- rule 3 (truck): e.g. {A61,A1}
    buffer_km             NUMERIC NOT NULL,       -- rule 3: closure within X km of the route line
    geom                  geometry(LineString, 4326) NOT NULL,
    UNIQUE (client_id, route_name)
);

CREATE TABLE IF NOT EXISTS core.client_facilities (
    id         BIGSERIAL PRIMARY KEY,
    client_id  TEXT NOT NULL REFERENCES core.clients ON DELETE CASCADE,
    name       TEXT NOT NULL,
    kind       TEXT NOT NULL,                     -- plant | terminal | warehouse | port
    geom       geometry(Point, 4326) NOT NULL,
    UNIQUE (client_id, name)
);
