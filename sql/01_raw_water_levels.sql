-- Step 3: raw layer for PEGELONLINE water levels.
-- "raw" = stored exactly as received, never edited. Everything later is rebuilt from here.
CREATE TABLE IF NOT EXISTS raw.water_levels (
    id           BIGSERIAL PRIMARY KEY,          -- auto-numbered row id
    station      TEXT        NOT NULL,           -- e.g. KAUB
    measured_at  TIMESTAMPTZ NOT NULL,           -- when the gauge measured (with time zone)
    level_cm     NUMERIC,                        -- water level in cm
    payload      JSONB,                          -- the full original JSON for this station
    loaded_at    TIMESTAMPTZ NOT NULL DEFAULT now(),  -- when OUR script saved it
    UNIQUE (station, measured_at)                -- same gauge + same time = same reading
);
