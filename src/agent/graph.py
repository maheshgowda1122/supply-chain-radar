"""Step 11: the alert agent as a LangGraph workflow.

    [1 understand] -> [2 gather context] -> [3 draft alert] -> [4 validate] -> [5 severity gate] -> [6 save]
                                                  |  LLM fails / invalid
                                                  +--------------------------> [template fallback] -+

Guardrails: read-only DB user for tools · JSON schema + pydantic validation · the rule decides severity,
the LLM only explains · HIGH alerts wait for human approval · template fallback if the LLM fails.
"""
import json
import os
import re
from typing import Any, TypedDict

import psycopg
from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from src.agent import tools
from src.llm.client import MODEL, LLMError, chat_json

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")
PROMPT_VERSION = "alert-v1"


class AlertDraft(BaseModel):
    title: str = Field(description="Max 90 characters, starts with the problem, e.g. 'Rhine low water at Kaub ...'")
    what_happened: str = Field(description="2-3 sentences, facts only, with the key numbers")
    impact_on_client: str = Field(description="1-2 sentences: what this means for THIS client's route")
    recommended_action: str = Field(description="1-2 concrete actions the logistics manager can take today")
    evidence_points: list[str] = Field(min_length=2, max_length=5,
                                       description="Short facts, each containing a number from the data")


class State(TypedDict, total=False):
    signal: dict
    context: dict
    draft: dict
    generated_by: str
    error: str
    status: str
    alert_id: int


SYSTEM = """You are a logistics risk analyst writing an alert for a supply-chain manager.
You receive ONE risk signal detected by rules, plus context data from the system.
Write a short, clear alert in English.
Rules:
- Use ONLY facts and numbers that appear in the data. Never invent numbers, dates, places or causes.
- The severity is already decided by the rules. Do not change it, do not exaggerate.
- Recommended actions must be concrete and realistic for logistics (book extra capacity, shift volume
  to rail/truck, inform customers, check alternative routes, monitor until a time).
- If the data shows the fallback option is also affected (e.g. truck route closures during low water),
  say so - that is the most valuable insight.
- Plain language, no marketing tone."""


def _json(x: Any) -> str:
    return json.dumps(x, default=str, ensure_ascii=False, indent=1)


# ---- nodes -----------------------------------------------------------------------------------
def understand(state: State) -> State:
    """Node 1: what kind of problem is this, and which tools does it need?"""
    s = state["signal"]
    s["tools"] = tools.TOOLS_FOR_RULE.get(s["rule"], ["routes"])
    return {"signal": s}


def gather_context(state: State) -> State:
    """Node 2: call the read-only tools for this signal type."""
    s, ev = state["signal"], state["signal"]["evidence"]
    ctx: dict[str, Any] = {"signal": {k: s[k] for k in ("rule", "severity", "route_name", "subject",
                                                        "value", "threshold", "first_detected")},
                           "signal_evidence": ev}
    for t in s["tools"]:
        if t == "routes":
            ctx["client_routes"] = tools.get_client_routes(s["client_id"])
        elif t == "water":
            ctx["water_level"] = tools.get_water_level_trend(ev.get("gauge") or s["subject"])
        elif t == "roads":
            ctx["road_events_on_truck_routes"] = tools.get_road_events(s["client_id"])
        elif t == "port":
            ctx["port_congestion_12h"] = tools.get_port_congestion(ev.get("port_area") or s["subject"])
        elif t == "news":
            ctx["news_near_sites_48h"] = tools.search_news(s["client_id"])
    return {"context": ctx}


def draft_with_llm(state: State) -> State:
    """Node 3: the LLM writes the alert from the context (structured output)."""
    user = (f"Client: {state['signal']['client_name']}\n"
            f"Severity (decided by rules): {state['signal']['severity'].upper()}\n\n"
            f"DATA:\n{_json(state['context'])}")
    try:
        d = chat_json(SYSTEM, user, AlertDraft, "draft_alert", PROMPT_VERSION)
        return {"draft": d.model_dump(), "generated_by": "llm"}
    except LLMError as err:
        return {"error": str(err)}


def validate(state: State) -> State:
    """Node 4: extra checks pydantic can't do. Any failure -> template fallback."""
    if state.get("error"):
        return {}
    d = state["draft"]
    problems = []
    if len(d["title"]) > 120:
        problems.append("title too long")
    if not all(re.search(r"\d", p) for p in d["evidence_points"]):
        problems.append("evidence point without a number")
    # every number in the evidence must exist somewhere in the context (no invented numbers)
    ctx_text = _json(state["context"])
    for p in d["evidence_points"]:
        for num in re.findall(r"\d+(?:\.\d+)?", p):
            if num not in ctx_text and num.rstrip("0").rstrip(".") not in ctx_text:
                problems.append(f"number {num} not found in data")
                break
    return {"error": "; ".join(problems)} if problems else {}


def template_fallback(state: State) -> State:
    """Guardrail: if the LLM fails, still send a correct (if plainer) alert."""
    s, ev = state["signal"], state["signal"]["evidence"]
    if s["rule"] == "low_water":
        title = f"Rhine low water at {ev.get('gauge')}: {ev.get('latest_cm')} cm (limit {ev.get('threshold_cm')} cm)"
        what = (f"{ev.get('gauge')} measured {ev.get('latest_cm')} cm at {ev.get('latest_at')}, trend "
                f"{ev.get('trend_cm_per_hour')} cm/h, projected {ev.get('projected_24h_cm')} cm in 24 h.")
        action = "Check barge load limits with your carrier and consider booking additional capacity."
    elif s["rule"] == "road_closure":
        title = f"{ev.get('road')}: {ev.get('impact') or ev.get('status')} near your truck route"
        what = ev.get("summary") or f"{ev.get('title')} ({ev.get('direction')})."
        action = "Check the detour with your haulier and adjust delivery times if needed."
    elif s["rule"] == "port_congestion":
        title = f"Port congestion at {ev.get('port_area')}: {ev.get('ships_at_anchor_last_hour')} ships at anchor"
        what = f"{ev.get('ships_at_anchor_last_hour')} ships waited at anchor in the last hour (limit {ev.get('limit')})."
        action = "Ask your shipping line for updated arrival times and warn customers about possible delays."
    else:
        title = f"{ev.get('event_type', 'Event')} near {ev.get('near_facility')}"
        what = f"{ev.get('event_type')} reported in {ev.get('place')}, {ev.get('distance_km')} km from {ev.get('near_facility')}."
        action = "Monitor the situation and confirm pickups/deliveries for the next 48 hours."
    return {"draft": {"title": title[:120], "what_happened": what,
                      "impact_on_client": f"Affects route: {s['route_name'] or 'your site'}.",
                      "recommended_action": action,
                      "evidence_points": [f"value {s['value']} vs threshold {s['threshold']}"]},
            "generated_by": "template"}


def severity_gate(state: State) -> State:
    """Node 5: HIGH alerts wait for a human; MEDIUM go out automatically. (Guardrail)"""
    return {"status": "pending_approval" if state["signal"]["severity"] == "high" else "approved"}


def save(state: State) -> State:
    """Node 6: store the alert (main DB user - the only write in the whole agent)."""
    s, d = state["signal"], state["draft"]
    with psycopg.connect(DATABASE_URL) as conn:
        row = conn.execute("""
            insert into agent.alerts (signal_id, signal_first_seen, client_id, severity, title, what_happened,
                impact_on_client, recommended_action, evidence_points, context, generated_by, model, status)
            values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            on conflict (signal_id, signal_first_seen) do nothing
            returning id""",
            (s["id"], s["first_detected"], s["client_id"], s["severity"], d["title"], d["what_happened"],
             d["impact_on_client"], d["recommended_action"], Jsonb(d["evidence_points"]),
             Jsonb(json.loads(_json(state["context"]))), state["generated_by"],
             MODEL if state["generated_by"] == "llm" else None, state["status"])).fetchone()
    return {"alert_id": row[0] if row else None}


# ---- edges -----------------------------------------------------------------------------------
def after_validate(state: State) -> str:
    return "fallback" if state.get("error") else "gate"


def build_graph():
    g = StateGraph(State)
    g.add_node("understand", understand)
    g.add_node("gather_context", gather_context)
    g.add_node("draft_with_llm", draft_with_llm)
    g.add_node("validate", validate)
    g.add_node("template_fallback", template_fallback)
    g.add_node("severity_gate", severity_gate)
    g.add_node("save", save)
    g.add_edge(START, "understand")
    g.add_edge("understand", "gather_context")
    g.add_edge("gather_context", "draft_with_llm")
    g.add_edge("draft_with_llm", "validate")
    g.add_conditional_edges("validate", after_validate, {"fallback": "template_fallback", "gate": "severity_gate"})
    g.add_edge("template_fallback", "severity_gate")
    g.add_edge("severity_gate", "save")
    g.add_edge("save", END)
    return g.compile()


GRAPH = build_graph()


def signals_needing_alerts() -> list[dict]:
    """Open HIGH/MEDIUM signals that don't have an alert for their current episode yet."""
    with psycopg.connect(DATABASE_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            select s.*, c.name as client_name
            from agent.risk_signals s
            join core.clients c using (client_id)
            left join agent.alerts a on a.signal_id = s.id and a.signal_first_seen = s.first_detected
            where s.status = 'open' and s.severity in ('high', 'medium') and a.id is null
            order by case s.severity when 'high' then 0 else 1 end, s.first_detected""")
        return cur.fetchall()


def run(limit: int = 10) -> dict:
    done = {"llm": 0, "template": 0}
    for sig in signals_needing_alerts()[:limit]:
        out = GRAPH.invoke({"signal": dict(sig)})
        done[out["generated_by"]] += 1
        note = f"  (fallback: {out['error']})" if out.get("error") else ""
        print(f"[{sig['severity'].upper():<6}] {out['status']:<16} {out['draft']['title']}{note}")
    return done


if __name__ == "__main__":
    print(run())
