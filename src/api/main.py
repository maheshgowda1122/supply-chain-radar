"""Step 13: a small REST API so a client's own systems (e.g. SAP, a TMS) can pull alerts.

Run locally:  uvicorn src.api.main:app --reload       Docs: http://127.0.0.1:8000/docs
In Docker:    http://127.0.0.1:8000/docs
Auth: if API_KEY is set, every call needs the header  X-API-Key: <key>
"""
import os
from datetime import datetime
from typing import Literal

import psycopg
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from psycopg.rows import dict_row
from pydantic import BaseModel

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")
API_KEY = os.getenv("API_KEY")

app = FastAPI(title="Supply Chain Disruption Radar API", version="1.0",
              description="Alerts about Rhine low water, Autobahn closures, strikes and port congestion.")


def check_key(x_api_key: str | None = Header(default=None)):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Missing or wrong X-API-Key")


class Alert(BaseModel):
    id: int
    client_id: str
    severity: str
    status: str
    title: str
    what_happened: str
    impact_on_client: str
    recommended_action: str
    evidence_points: list[str]
    generated_by: str
    created_at: datetime


class Feedback(BaseModel):
    useful: bool
    comment: str | None = None


def rows(sql: str, params: tuple = ()) -> list[dict]:
    with psycopg.connect(DATABASE_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


ALERT_COLS = """id, client_id, severity, status, title, what_happened, impact_on_client,
                recommended_action, evidence_points, generated_by, created_at"""


@app.get("/health")
def health():
    rows("select 1")
    return {"status": "ok"}


@app.get("/alerts", response_model=list[Alert], dependencies=[Depends(check_key)])
def list_alerts(client: str = Query(..., description="client_id, e.g. rheinchem_demo"),
                status: Literal["approved", "sent", "pending_approval", "rejected"] | None = None,
                limit: int = Query(50, le=500)):
    """Latest alerts for one client (newest first). Rejected alerts are hidden unless asked for."""
    sql = f"select {ALERT_COLS} from agent.alerts where client_id = %s"
    params: list = [client]
    if status:
        sql += " and status = %s"
        params.append(status)
    else:
        sql += " and status in ('approved', 'sent')"
    sql += " order by created_at desc limit %s"
    params.append(limit)
    return rows(sql, tuple(params))


@app.get("/alerts/{alert_id}", response_model=Alert, dependencies=[Depends(check_key)])
def get_alert(alert_id: int):
    found = rows(f"select {ALERT_COLS} from agent.alerts where id = %s", (alert_id,))
    if not found:
        raise HTTPException(status_code=404, detail="Alert not found")
    return found[0]


@app.post("/alerts/{alert_id}/feedback", dependencies=[Depends(check_key)])
def give_feedback(alert_id: int, fb: Feedback):
    """'Was this alert useful?' - the FDE habit of measuring whether the client actually gets value."""
    if not rows("select 1 from agent.alerts where id = %s", (alert_id,)):
        raise HTTPException(status_code=404, detail="Alert not found")
    with psycopg.connect(DATABASE_URL) as conn:
        conn.execute("insert into agent.alert_feedback (alert_id, useful, comment, source) values (%s,%s,%s,'api')",
                     (alert_id, fb.useful, fb.comment))
    return {"ok": True}
