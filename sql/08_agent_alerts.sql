-- Step 11: alerts written by the agent, and a READ-ONLY database user for the agent's tools.

CREATE TABLE IF NOT EXISTS agent.alerts (
    id                  BIGSERIAL PRIMARY KEY,
    signal_id           BIGINT NOT NULL REFERENCES agent.risk_signals ON DELETE CASCADE,
    signal_first_seen   TIMESTAMPTZ NOT NULL,          -- one alert per "episode" of a signal
    client_id           TEXT NOT NULL,
    severity            TEXT NOT NULL,                 -- copied from the rule: rules decide, AI explains
    title               TEXT NOT NULL,
    what_happened       TEXT NOT NULL,
    impact_on_client    TEXT NOT NULL,
    recommended_action  TEXT NOT NULL,
    evidence_points     JSONB NOT NULL,                -- short facts with numbers, quoted from the data
    context             JSONB NOT NULL,                -- everything the tools returned (audit trail)
    generated_by        TEXT NOT NULL,                 -- llm | template (fallback)
    model               TEXT,
    status              TEXT NOT NULL,                 -- pending_approval | approved | rejected | sent
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_at          TIMESTAMPTZ,
    decided_by          TEXT,
    UNIQUE (signal_id, signal_first_seen)
);

-- Guardrail: the agent's tools connect as this user and can only READ.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'radar_agent') THEN
        CREATE ROLE radar_agent LOGIN PASSWORD 'agent_readonly';
    END IF;
END $$;
GRANT USAGE ON SCHEMA core, staging, marts, agent TO radar_agent;
GRANT SELECT ON ALL TABLES IN SCHEMA core, staging, marts, agent TO radar_agent;
ALTER DEFAULT PRIVILEGES IN SCHEMA core, staging, marts, agent GRANT SELECT ON TABLES TO radar_agent;
