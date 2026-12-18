"""Step 13: deliver approved alerts to the channels each client chose (core.clients.alert_channels).

Channels (each is switched on by a setting in .env; missing setting = channel skipped, not an error):
  ntfy   NTFY_TOPIC          free phone push notifications (https://ntfy.sh), no account needed
  teams  TEAMS_WEBHOOK_URL   Microsoft Teams channel (Workflows "post to a channel when a webhook request is received")
  email  SMTP_HOST, SMTP_USER, SMTP_PASSWORD, ALERT_EMAIL_TO
Every attempt is logged in agent.alert_deliveries; an alert becomes 'sent' once at least one channel worked.
Run once by hand:  python -m src.alerts.sender
"""
import os
import smtplib
from email.message import EmailMessage

import httpx
import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")
NTFY_SERVER = os.getenv("NTFY_SERVER", "https://ntfy.sh")
DASHBOARD_URL = os.getenv("DASHBOARD_URL", "http://127.0.0.1:8501")

SEVERITY_EMOJI = {"high": "🔴", "medium": "🟠", "low": "🟡"}


class NotConfigured(Exception):
    pass


def text_body(a: dict) -> str:
    ev = " · ".join(a["evidence_points"] or [])
    return (f"{a['what_happened']}\n\nImpact: {a['impact_on_client']}\n"
            f"Recommended action: {a['recommended_action']}\n\nEvidence: {ev}")


def send_ntfy(a: dict):
    topic = os.getenv("NTFY_TOPIC")
    if not topic:
        raise NotConfigured("NTFY_TOPIC not set")
    # JSON publishing: safe for emoji and umlauts in the title (headers are not)
    r = httpx.post(NTFY_SERVER, timeout=20, json={
        "topic": topic,
        "title": f"{SEVERITY_EMOJI.get(a['severity'], '')} {a['client_name']}: {a['title']}",
        "message": text_body(a),
        "priority": 5 if a["severity"] == "high" else 4,
        "tags": ["warning"] if a["severity"] == "high" else ["truck"],
    })
    r.raise_for_status()


def send_teams(a: dict):
    url = os.getenv("TEAMS_WEBHOOK_URL")
    if not url:
        raise NotConfigured("TEAMS_WEBHOOK_URL not set")
    card = {
        "type": "AdaptiveCard", "version": "1.4",
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "body": [
            {"type": "TextBlock", "size": "Medium", "weight": "Bolder", "wrap": True,
             "text": f"{SEVERITY_EMOJI.get(a['severity'], '')} {a['title']}"},
            {"type": "TextBlock", "isSubtle": True, "spacing": "None",
             "text": f"{a['client_name']} · {a['severity'].upper()}"},
            {"type": "TextBlock", "wrap": True, "text": a["what_happened"]},
            {"type": "FactSet", "facts": [
                {"title": "Impact", "value": a["impact_on_client"]},
                {"title": "Action", "value": a["recommended_action"]}]},
            {"type": "TextBlock", "wrap": True, "isSubtle": True,
             "text": "Evidence: " + " · ".join(a["evidence_points"] or [])},
        ],
    }
    r = httpx.post(url, timeout=20, json={"type": "message", "attachments": [
        {"contentType": "application/vnd.microsoft.card.adaptive", "content": card}]})
    r.raise_for_status()


def send_email(a: dict):
    host, user, pw, to = (os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "ALERT_EMAIL_TO"))
    if not all([host, user, pw, to]):
        raise NotConfigured("SMTP_HOST / SMTP_USER / SMTP_PASSWORD / ALERT_EMAIL_TO not set")
    msg = EmailMessage()
    msg["Subject"] = f"[{a['severity'].upper()}] {a['client_name']}: {a['title']}"
    msg["From"], msg["To"] = user, to
    msg.set_content(text_body(a) + f"\n\nDashboard: {DASHBOARD_URL}")
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=20) as s:
        s.starttls()
        s.login(user, pw)
        s.send_message(msg)


CHANNELS = {"ntfy": send_ntfy, "teams": send_teams, "email": send_email}


def due_alerts(conn) -> list[dict]:
    """Approved alerts that still have a channel without a delivery attempt."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            select a.*, c.name as client_name, c.alert_channels
            from agent.alerts a join core.clients c using (client_id)
            where a.status = 'approved'
            order by case a.severity when 'high' then 0 else 1 end, a.created_at""")
        alerts = cur.fetchall()
        cur.execute("select alert_id, channel from agent.alert_deliveries")
        tried = {(r["alert_id"], r["channel"]) for r in cur.fetchall()}
    for a in alerts:
        a["todo"] = [ch for ch in a["alert_channels"] if ch in CHANNELS and (a["id"], ch) not in tried]
    return [a for a in alerts if a["todo"]]


def run() -> dict:
    counts = {"sent": 0, "failed": 0, "skipped": 0}
    with psycopg.connect(DATABASE_URL) as conn:
        for a in due_alerts(conn):
            for ch in a["todo"]:
                try:
                    CHANNELS[ch](a)
                    status, detail = "sent", None
                except NotConfigured as err:
                    status, detail = "skipped", str(err)
                except (httpx.HTTPError, smtplib.SMTPException, OSError) as err:
                    status, detail = "failed", f"{type(err).__name__}: {str(err)[:200]}"
                counts[status] += 1
                conn.execute("""insert into agent.alert_deliveries (alert_id, channel, status, detail)
                                values (%s, %s, %s, %s)
                                on conflict (alert_id, channel) do update
                                set status = excluded.status, detail = excluded.detail, created_at = now()""",
                             (a["id"], ch, status, detail))
                print(f"  alert {a['id']:<4} {ch:<6} {status:<8} {detail or a['title']}")
            # 'sent' once any channel delivered it
            conn.execute("""update agent.alerts set status = 'sent'
                            where id = %s and exists (select 1 from agent.alert_deliveries d
                                                      where d.alert_id = %s and d.status = 'sent')""",
                         (a["id"], a["id"]))
            conn.commit()
    return counts


if __name__ == "__main__":
    print(run())
