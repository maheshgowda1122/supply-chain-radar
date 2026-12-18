# 🛰️ Supply Chain Disruption Radar

[![CI](https://github.com/maheshgowda1122/supply-chain-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/maheshgowda1122/supply-chain-radar/actions/workflows/ci.yml)

**Early, explained warnings for German logistics routes – built from live public data.**

The radar watches **Rhine water levels, Autobahn closures, strike news and port congestion**, matches them
against each client's routes, and sends an **explained alert with a recommended action** before a disruption
hits production.

> *Kaub at 95 cm and falling 2 cm/h – below RheinChem's 100 cm limit. Barges Rotterdam → Ludwigshafen will run
> at reduced load within 24 h, and the A61 truck fallback is closed near Koblenz. Recommended: book extra barge
> capacity today, move urgent loads to rail.*

![Dashboard](docs/img/dashboard_map.png)
<!-- add screenshots to docs/img/: dashboard_map.png, risks_alert.png, river_watch.png, phone_alert.png -->

🎬 **Demo video:** _link coming_ · 📄 [Discovery](docs/01_discovery.md) · 🏗️ [Architecture](docs/02_architecture.md) · 🧭 [Decisions (ADRs)](docs/adr)

---

## Why
When the Rhine at **Kaub** runs low, barges can only carry part of their load – freight costs jump and
chemical plants slow down (2018, 2022). The warning signs are public, but scattered across gauge websites,
traffic services and news. This project connects them, per client.

## What it does
| | |
|---|---|
| **4 live sources** | PEGELONLINE (36 Rhine gauges) · Autobahn GmbH (A1, A3, A7, A61) · GDELT (strikes/blockades in DE/NL/CH/BE) · Digitraffic AIS (live ship stream) |
| **Batch + streaming** | Prefect flows with retries and validation; an always-on asyncio worker for AIS (filter → downsample → buffer → batch insert) |
| **Clean, tested data** | dbt layers `raw → staging → core → marts` with PostGIS geometry and **27 data tests**, rebuilt every 15 min |
| **Client config (FDE)** | One validated YAML per client: routes as map lines, thresholds, alert channels – `make onboard` |
| **Risk engine** | 4 transparent SQL rules (low water incl. 24 h forecast, port congestion, road events near the route, news near sites) with a signal lifecycle – no duplicate alerts |
| **Local LLM** | Llama 3.1 8B via Ollama classifies German road-event text into structured facts; schema-constrained, validated, logged, **evaluated** |
| **AI agent** | LangGraph workflow writes the alert from read-only tools; HIGH alerts wait for **human approval** |
| **Delivery** | Phone push (ntfy), Teams, email · REST API for SAP/TMS · 👍/👎 feedback loop |
| **Dashboard** | Streamlit + pydeck: live map, risks & approvals, river/road/port watch, news, system health |

## Architecture
```mermaid
flowchart LR
  S[4 live sources] --> I[Prefect flows + AIS worker] --> DB[(PostgreSQL + PostGIS<br/>raw → staging → core → marts)]
  Y[client YAML] --> DB
  DB --> R[Risk engine<br/>SQL rules] --> A[LangGraph agent<br/>+ local LLM] --> O[Dashboard · API · ntfy/Teams/email]
```
Details: [docs/02_architecture.md](docs/02_architecture.md)

## Engineering highlights
- **Rules decide, AI explains.** Severity comes from SQL rules anyone can read; the LLM never sets it ([ADR 0003](docs/adr/0003-rules-decide-llm-explains.md)).
- **Five agent guardrails:** read-only DB user for tools · JSON schema + pydantic · every number in an alert must exist in the data · HIGH alerts need human approval · template fallback when the LLM fails.
- **Measured, not assumed.** Road-event classifier on 50 hand-labelled events:

  | Version | Change | Impact accuracy |
  |---|---|---|
  | road-v1 | basic prompt | 62 % |
  | road-v2 | ordered rules + examples in the prompt | 74 % |
  | road-v3 | + deterministic ramp guardrail ([ADR 0006](docs/adr/0006-ramp-guardrail.md)) | **__ %** <!-- fill in from `make eval` --> |

- **Data volume under control:** filtering + downsampling turn ~2,500 AIS messages/min into ~1 row per ship per 2 min; idempotent loads and upserts – a road closure seen 500 times is one row.
- **Alert fatigue handled:** the first live run flagged 10 road signals, mostly roadworks running since 2023; severity now depends on recency and LLM-classified impact.
- **Resilient ingestion:** retries, 1 h lookback for late GDELT files, reconnect with exponential backoff for the stream, freshness checks that caught a real outage.
- **CI on every pull request:** ruff · 18 unit tests · full SQL schema · `dbt build` · integration tests of the risk engine on a fresh PostGIS.

## Tech stack
Python 3.12 · PostgreSQL 16 + PostGIS · dbt · Prefect 3 · asyncio/MQTT · Ollama (Llama 3.1 8B) · LangGraph · pydantic ·
FastAPI · Streamlit + pydeck · Docker Compose · GitHub Actions · ruff · pytest

## Run it locally
```bash
git clone https://github.com/maheshgowda1122/supply-chain-radar.git && cd supply-chain-radar
cp .env.example .env
brew install ollama && brew services start ollama && ollama pull llama3.1:8b   # optional: local LLM
docker compose up -d --build          # database, Prefect, flows, AIS worker, API, dashboard
python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
make onboard                          # load the demo clients
```
Open: **dashboard** http://127.0.0.1:8501 · **API docs** http://127.0.0.1:8000/docs · **Prefect** http://127.0.0.1:4200

Useful commands: `make risk` · `make agent` · `make send` · `make dbt` · `make freshness` · `make lint` · `make test` · `make eval`

Deploying to a cloud VM: [docs/DEPLOY.md](docs/DEPLOY.md)

## Project structure
```
src/            ingestion (pegel, autobahn, gdelt, ais_*), flows/, risk_engine, llm/, agent/, alerts/, api/, dashboard/
dbt/            staging → core → marts models + data tests
sql/            database schema, applied in order
clients/        one YAML per client (the FDE contract)
tests/          unit + integration tests (run in CI)
docs/           discovery, architecture, ADRs, runbook, onboarding, integrations, deploy, demo script
```

## Documentation (FDE handover)
| Doc | For |
|---|---|
| [01 Discovery](docs/01_discovery.md) | Client, problem, stakeholders, success metrics |
| [02 Architecture](docs/02_architecture.md) | Components, data layers, schedules |
| [ADRs](docs/adr) | Why X over Y (7 decisions) |
| [04 Runbook](docs/04_runbook.md) | What to do when a feed breaks |
| [05 Onboarding](docs/05_onboarding.md) | New client in 30 minutes |
| [06 Integrations](docs/06_integrations.md) | ntfy, Teams, email, REST API, feedback |
| [Deploy](docs/DEPLOY.md) | One-script deployment to a cloud VM |

## Known limitations & roadmap
- **No open live AIS feed for Rotterdam/Hamburg** today (aisstream.io closed sign-ups); port watch uses Baltic ports via Digitraffic. The source layer is pluggable ([ADR 0005](docs/adr/0005-pluggable-ais-source.md)).
- Route lines use ~10 waypoints, not exact road geometry; a 5 km buffer compensates. Next: snap routes to OpenStreetMap.
- Rhine low-water forecast is a 3 h linear trend; next: official BfG water-level forecasts.
- Labels for the LLM evaluation come from a single annotator; next: a second annotator and a larger set.
- Runs on one machine; the cloud setup is deployment-ready but not permanently hosted.

## Lessons learned
See [LEARNINGS.md](LEARNINGS.md) – one line per problem solved while building this.

---
Built by **Mahesh Gowda Sonnegowda** · Data / AI engineering portfolio project, Berlin, 2026
