# ADR 0003 · Rules decide the risk, the LLM only explains it

**Decision:** severity is computed by four transparent SQL rules. The LLM (a) turns German road-event text into
structured facts and (b) writes the alert text. It never sets severity.

**Why:** rules are cheap, deterministic, testable in CI and explainable ("Kaub 95 cm < 100 cm threshold").
A client must be able to ask *why* an alert fired. LLM output is constrained by a JSON schema, validated by
pydantic, and every number in an alert must exist in the data (otherwise a template fallback is used).

**Consequences:** a new risk type needs a new rule (SQL), not a new prompt.
