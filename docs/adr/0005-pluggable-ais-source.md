# ADR 0005 · Pluggable AIS sources (Digitraffic instead of aisstream.io)

**Context:** the planned AIS provider (aisstream.io, covering Hamburg/Rotterdam) closed new sign-ups mid-project.

**Decision:** `src/ais_sources.py` defines a registry of async generators that all yield the same normalized
message; the worker only consumes that interface. Digitraffic (Finnish Transport Infrastructure Agency, open data,
no key, MQTT over WebSocket) is the current source; port watch covers Helsinki, HaminaKotka and Turku.

**Consequences:** switching to Rotterdam/Hamburg is one new function plus `AIS_SOURCE=...` in `.env`.
Known limitation: no live port-congestion signal for Rotterdam today.
