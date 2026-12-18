# 06 · Integrations

## Push notifications (ntfy)
`NTFY_TOPIC=<private-topic>` in `.env` → install the ntfy app → subscribe to the topic. HIGH = priority 5.

## Microsoft Teams
In the Teams channel: **Workflows → "Post to a channel when a webhook request is received"** → copy the URL →
`TEAMS_WEBHOOK_URL=...` in `.env`. Alerts arrive as Adaptive Cards.

## Email
`SMTP_HOST`, `SMTP_PORT` (587), `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_EMAIL_TO` in `.env`.

## REST API (for SAP / TMS)
Interactive docs: `http://127.0.0.1:8000/docs`. Optional auth: set `API_KEY`, then send the header `X-API-Key`.
```
curl "http://127.0.0.1:8000/alerts?client=rheinchem_demo"
curl "http://127.0.0.1:8000/alerts/12"
curl -X POST "http://127.0.0.1:8000/alerts/12/feedback" -H "Content-Type: application/json" \
     -d '{"useful": true, "comment": "booked extra barge capacity early"}'
```

## Feedback loop
👍/👎 in the dashboard or `POST /feedback` → `agent.alert_feedback` → "Alert quality" on the health page.
