# 02 · Architecture

```mermaid
flowchart LR
  subgraph Sources
    P[PEGELONLINE<br/>Rhine gauges]
    A[Autobahn API<br/>A1 A3 A7 A61]
    G[GDELT<br/>strike news]
    D[Digitraffic AIS<br/>live ships]
  end
  subgraph Ingestion
    PF[Prefect flows<br/>batch, retries, validation]
    W[AIS worker<br/>MQTT stream]
  end
  subgraph DB[PostgreSQL + PostGIS]
    R[(raw)] --> S[(staging)] --> C[(core)] --> M[(marts)]
    CFG[(core.client_*)]
    AG[(agent: signals, alerts,<br/>llm_calls, feedback)]
  end
  P & A & G --> PF --> R
  D --> W --> R
  Y[clients/*.yaml] -->|make onboard| CFG
  M & CFG --> RE[Risk engine<br/>4 SQL rules] --> AG
  R -.German text.-> L[Local LLM<br/>road classifier] --> AG
  AG --> AGT[LangGraph agent<br/>writes alerts] --> AG
  AG --> SEND[ntfy · Teams · email]
  AG --> API[FastAPI]
  M & AG --> DASH[Streamlit dashboard]
```

## Components
| Component | Tech | Schedule |
|---|---|---|
| Rhine water levels (36 gauges) | Python + httpx → `raw.water_levels` | every 15 min |
| Autobahn events (upsert, `first_seen`/`last_seen`) | → `raw.road_events` | every 10 min |
| GDELT events (1 h lookback, FIPS + CAMEO filter) | → `raw.gdelt_events` | every 15 min |
| AIS ships (filter → downsample → buffer → batch insert) | aiomqtt, asyncio → `raw.ais_messages` | continuous |
| Transformations + 27 data tests | dbt, PostGIS | every 15 min |
| Road-event classifier | Ollama (Llama 3.1 8B), JSON schema, pydantic, ramp guardrail | every 10 min |
| Risk engine (low water, port, road, news) | SQL rules with signal lifecycle | every 15 min |
| Alert agent | LangGraph, read-only tools, number check, template fallback, HIGH → human approval | every 15 min |
| Delivery | ntfy / Teams / SMTP, delivery log | every 5 min |
| API | FastAPI (`/alerts`, `/alerts/{id}`, `/feedback`) | always on |
| Dashboard | Streamlit + pydeck (7 tabs, approval, feedback) | always on |
| Orchestration | Prefect 3 (`serve_all`, 9 deployments) | |
| Runtime | Docker Compose (6 services locally; + Ollama and Caddy in the cloud) | |
| CI | GitHub Actions: ruff, pytest, SQL, dbt build, PostGIS integration tests | every push / PR |

## Data layers
| Layer | Rule |
|---|---|
| `raw` | Exactly as received, never edited (everything can be rebuilt from here) |
| `staging` | Typed, cleaned, PostGIS geometry |
| `core` | Business objects: gauges, clients, routes, facilities |
| `marts` | Answers: `water_level_trends`, `active_road_events`, `port_congestion_hourly` |
| `agent` | Risk signals, LLM classifications, alerts, LLM call log, deliveries, feedback |

The dashboard and API read only `core`, `marts` and `agent` – never `raw`.
