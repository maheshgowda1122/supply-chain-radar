-- Step 5a: raw layer for Autobahn GmbH traffic events (closures + warnings).
-- A closure stays in the API for days, so we fetch the same one many times.
-- One row per event: first_seen = when we first saw it, last_seen = latest fetch that still had it.
CREATE TABLE IF NOT EXISTS raw.road_events (
    id          BIGSERIAL PRIMARY KEY,
    road        TEXT        NOT NULL,          -- e.g. A1
    service     TEXT        NOT NULL,          -- 'closure' or 'warning'
    identifier  TEXT        NOT NULL,          -- the API's own id for the event
    title       TEXT,                          -- e.g. "A1 | Hasetal - Wallenhorster Straße"
    subtitle    TEXT,                          -- direction, e.g. "Osnabrück -> Bremen"
    is_blocked  BOOLEAN,                       -- road fully blocked right now?
    is_future   BOOLEAN,                       -- planned for later?
    start_ts    TIMESTAMPTZ,                   -- when it starts (often missing)
    lat         DOUBLE PRECISION,
    lon         DOUBLE PRECISION,
    payload     JSONB,                         -- full original JSON (incl. geometry line)
    first_seen  TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (road, service, identifier)
);
