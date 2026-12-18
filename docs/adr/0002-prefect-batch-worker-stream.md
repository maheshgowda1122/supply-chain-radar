# ADR 0002 · Prefect for batch, a dedicated worker for streaming

**Decision:** scheduled Prefect flows for the three batch APIs; a separate always-on asyncio worker for AIS.

**Why:** batch sources change every 10–15 min – a scheduler with retries, logs and run history fits.
AIS pushes thousands of messages per minute over a connection that never ends – that is not a job that finishes,
so it runs as its own service with buffering and reconnect backoff.

**Alternatives:** Airflow (heavier to run locally; same concepts); AIS inside a Prefect flow (fights the scheduler model).
