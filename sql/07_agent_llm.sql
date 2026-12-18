-- Step 10: every LLM call is logged (cost, speed, failures), and road events get an LLM classification.
CREATE TABLE IF NOT EXISTS agent.llm_calls (
    id                BIGSERIAL PRIMARY KEY,
    purpose           TEXT NOT NULL,              -- e.g. classify_road_event
    provider          TEXT NOT NULL,              -- ollama | claude
    model             TEXT NOT NULL,
    prompt_version    TEXT NOT NULL,              -- change it when you change the prompt
    input_tokens      INTEGER,
    output_tokens     INTEGER,
    duration_ms       INTEGER,
    cost_usd          NUMERIC(10, 6) NOT NULL DEFAULT 0,   -- 0 for local models
    ok                BOOLEAN NOT NULL,
    error             TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS agent.road_event_classifications (
    road            TEXT NOT NULL,
    service         TEXT NOT NULL,
    identifier      TEXT NOT NULL,
    text_hash       TEXT NOT NULL,                -- re-classify only if the event text changed
    impact          TEXT NOT NULL,                -- full_closure | lane_reduction | ramp_closure | traffic_jam | other
    affects_trucks  BOOLEAN NOT NULL,
    expected_end    TIMESTAMPTZ,
    summary_en      TEXT NOT NULL,
    provider        TEXT NOT NULL,
    model           TEXT NOT NULL,
    prompt_version  TEXT NOT NULL,
    classified_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (road, service, identifier)
);
