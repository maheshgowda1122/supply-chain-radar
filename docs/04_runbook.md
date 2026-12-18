# 04 · Runbook – what to do when something breaks

First look: **dashboard → 🩺 System health**, **Prefect UI → Runs** (red = failed), `docker compose ps`.

| Symptom | Likely cause | Check | Fix |
|---|---|---|---|
| All flows red, "connection refused" | Database down | `docker compose ps` | `docker compose up -d` |
| Water levels stale | PEGELONLINE down / changed | Prefect log of `pegel_flow`; open the API URL in a browser | Retries handle short outages; field change → adjust `src/pegel.py` |
| KAUB missing | Gauge renamed or offline | dbt test `assert_kaub_is_present` fails | Check the PEGELONLINE station list; update `key_gauge` in the client YAML |
| Road events stale | Autobahn API outage | `make freshness` → `road_events` WARN | Wait; the flow retries every 10 min |
| GDELT "Not published yet (404)" | GDELT index ahead of the upload | Log line | Nothing – the 1 h lookback picks it up next run |
| Ships stale | MQTT disconnect | `docker compose logs ais-worker` | Worker reconnects with backoff; else `docker compose restart ais-worker` |
| LLM calls failing | Ollama not running | Dashboard → LLM usage → failures; `ollama list` | `brew services start ollama`; alerts still go out via the template fallback |
| Alerts not delivered | Channel not configured / failed | `select * from agent.alert_deliveries order by created_at desc;` | Set `NTFY_TOPIC` / `TEAMS_WEBHOOK_URL` / SMTP in `.env`, `docker compose up -d` |
| Too many alerts | Rule too sensitive | `select rule, severity, count(*) from agent.risk_signals group by 1, 2;` | Tune thresholds in the client YAML or the rule SQL in `src/risk_engine.py` |
| `dbt_flow` red | A data test failed | The Prefect log names the failing test | Fix the data or model; never silence a test without a reason |

**After any code change:** `docker compose up -d --build` (containers run the code they were built with).
**Backup:** `docker exec radar-db pg_dump -U radar -d radar -Fc > backups/radar_$(date +%Y%m%d).dump`
