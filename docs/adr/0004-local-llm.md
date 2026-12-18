# ADR 0004 · Local LLM (Ollama) instead of a paid API

**Decision:** Llama 3.1 8B via Ollama by default; the Claude API is supported through `LLM_PROVIDER=claude`.

**Why:** zero cost, and no client data leaves the machine – a real argument for German clients (GDPR, data
residency). Every call is logged (tokens, latency, failures) in `agent.llm_calls`.

**Trade-off:** a small local model is less accurate. Measured on 50 labelled road events:
prompt v1 62 % → v2 74 % → v3 with a deterministic guardrail (ADR 0006). The provider switch makes a
model comparison a one-line change.
