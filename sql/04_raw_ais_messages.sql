-- Step 6: raw layer for live ship positions (AIS), received as a stream.
-- Downsampled: about one position per ship every 2 minutes (or when its status changes).
CREATE TABLE IF NOT EXISTS raw.ais_messages (
    id         BIGSERIAL PRIMARY KEY,
    source     TEXT        NOT NULL,          -- which provider, e.g. 'digitraffic'
    mmsi       BIGINT      NOT NULL,          -- the ship's unique 9-digit radio id
    ts         TIMESTAMPTZ NOT NULL,          -- when the ship sent this position
    lat        DOUBLE PRECISION NOT NULL,
    lon        DOUBLE PRECISION NOT NULL,
    sog        REAL,                          -- speed over ground, knots
    cog        REAL,                          -- course over ground, degrees
    heading    SMALLINT,                      -- where the bow points, degrees
    nav_stat   SMALLINT,                      -- 0 under way, 1 at anchor, 5 moored, ...
    area       TEXT,                          -- which watch box it was in, e.g. HELSINKI
    payload    JSONB,                         -- original message
    loaded_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source, mmsi, ts)
);
CREATE INDEX IF NOT EXISTS ais_messages_area_ts ON raw.ais_messages (area, ts);
