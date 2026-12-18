# ADR 0006 · Deterministic guardrail for ramp closures (evaluation-driven)

**Context:** evaluation on 50 labelled events showed one dominant error: ramp closures ("Abfahrt von…",
"Auffahrt auf…") were classified as full closures, because their lane symbols say CLOSED. Better prompting
reduced the errors (62 % → 74 %) but did not remove them.

**Decision:** a regex rule recognises ramp events and overrides the LLM's impact for them
(`ramp_closure`, `affects_trucks = false`). Covered by unit tests in CI.

**Principle:** what a pattern can decide reliably should not be left to an LLM.
