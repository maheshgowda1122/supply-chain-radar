-- Step 9: output of the risk engine. One row per detected problem, with a lifecycle:
-- open (still detected) -> resolved (no longer detected). The agent (Step 11) reacts to NEW open signals.
CREATE TABLE IF NOT EXISTS agent.risk_signals (
    id              BIGSERIAL PRIMARY KEY,
    signal_key      TEXT NOT NULL UNIQUE,     -- client|route|rule|subject -> identifies "the same problem"
    client_id       TEXT NOT NULL REFERENCES core.clients ON DELETE CASCADE,
    route_name      TEXT,                     -- null for site-based rules (news near a facility)
    rule            TEXT NOT NULL,            -- low_water | port_congestion | road_closure | news_event
    subject         TEXT NOT NULL,            -- e.g. KAUB, HAMINAKOTKA, a road event id, a news event id
    severity        TEXT NOT NULL,            -- low | medium | high
    value           NUMERIC,                  -- measured value (e.g. 95 cm, 8 ships, 2.1 km)
    threshold       NUMERIC,                  -- the client's limit it was compared with
    evidence        JSONB NOT NULL,           -- the facts behind the signal (the agent quotes these)
    status          TEXT NOT NULL DEFAULT 'open',   -- open | resolved
    first_detected  TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_detected   TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at     TIMESTAMPTZ,
    times_detected  INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS risk_signals_open ON agent.risk_signals (status, client_id);
