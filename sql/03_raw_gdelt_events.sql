-- Step 5b: raw layer for GDELT 2.0 events (world news, coded every 15 minutes).
-- We keep only events located in DE / NL / CH / BE with relevant event types.
CREATE TABLE IF NOT EXISTS raw.gdelt_events (
    event_id        BIGINT PRIMARY KEY,        -- GLOBALEVENTID, unique per event
    event_date      DATE,                      -- day the event happened (SQLDATE)
    date_added      TIMESTAMPTZ,               -- when GDELT added it (UTC)
    event_code      TEXT,                      -- CAMEO code, e.g. 143 = strike/boycott
    event_root_code TEXT,                      -- first two digits, e.g. 14 = protest
    goldstein       NUMERIC,                   -- -10 (very destabilising) .. +10
    num_mentions    INTEGER,                   -- how many articles mention it
    avg_tone        NUMERIC,                   -- negative = negative coverage
    actor1_name     TEXT,
    actor2_name     TEXT,
    place_name      TEXT,                      -- where it happened
    country_code    TEXT,                      -- FIPS code: GM = Germany, NL, SZ, BE
    lat             DOUBLE PRECISION,
    lon             DOUBLE PRECISION,
    source_url      TEXT,                      -- the news article
    source_file     TEXT,                      -- which 15-min GDELT file it came from
    payload         JSONB,                     -- all 61 original columns
    loaded_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
