-- Step 13: where each alert was delivered, and whether the client found it useful.
CREATE TABLE IF NOT EXISTS agent.alert_deliveries (
    id          BIGSERIAL PRIMARY KEY,
    alert_id    BIGINT NOT NULL REFERENCES agent.alerts ON DELETE CASCADE,
    channel     TEXT NOT NULL,                 -- ntfy | teams | email
    status      TEXT NOT NULL,                 -- sent | failed | skipped
    detail      TEXT,                          -- error message or "not configured"
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (alert_id, channel)
);

CREATE TABLE IF NOT EXISTS agent.alert_feedback (
    id          BIGSERIAL PRIMARY KEY,
    alert_id    BIGINT NOT NULL REFERENCES agent.alerts ON DELETE CASCADE,
    useful      BOOLEAN NOT NULL,
    comment     TEXT,
    source      TEXT NOT NULL,                 -- dashboard | api
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

GRANT SELECT ON agent.alert_deliveries, agent.alert_feedback TO radar_agent;
