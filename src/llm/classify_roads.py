"""Step 10: classify Autobahn events with an LLM.

Input:  the German text of each event (title, direction, description lines, lane symbols)
Output: impact category, affects_trucks, expected_end, an English one-line summary
Only events that are new or whose text changed are sent to the LLM (no repeated cost/time).
Run once by hand:  python -m src.llm.classify_roads
"""
import hashlib
import os
import re
from datetime import datetime
from typing import Literal

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from src.llm.client import MODEL, PROVIDER, LLMError, chat_json

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")
PROMPT_VERSION = "road-v4"   # v4: guardrail also rewrites the summary (v1 62%, v2 74%, v3 92%)
BATCH_LIMIT = int(os.getenv("CLASSIFY_LIMIT", "30"))    # max events per run (local LLMs are slow-ish)


class RoadEventClass(BaseModel):
    impact: Literal["full_closure", "lane_reduction", "ramp_closure", "traffic_jam", "other"]
    affects_trucks: bool
    expected_end: str | None = Field(description="ISO 8601 date-time if the text states when it ends, else null")
    summary_en: str = Field(description="One English sentence, max 25 words")


SYSTEM = """You classify German Autobahn traffic events for a logistics company that moves goods by truck.
Read the event (German text) and classify its impact on THROUGH-traffic on the Autobahn main carriageway.

Decide in this order - the first rule that matches wins:
1. ramp_closure: the event is about an exit, entry, junction ramp or access road, NOT the main carriageway.
   Signs: "Abfahrt von der ...", "Auffahrt auf die ...", "Von Auffahrt", "Zufahrtsstraße",
   or the Direction line names a junction like "AS ...", "AD ...", "AK ..." followed by "(aus Richtung ...)".
   IMPORTANT: for these events the lane symbols describe the RAMP. "CLOSED" symbols do NOT mean the
   Autobahn is closed. Through-traffic continues, so affects_trucks = false.
2. full_closure: the main carriageway in at least one direction is completely closed:
   "Vollsperrung", "Richtungsfahrbahn gesperrt", or every lane symbol on one side of SEPARATE is CLOSED
   for a road section ("zwischen AS X und AS Y"). affects_trucks = true.
3. lane_reduction: some lanes closed or narrowed but traffic passes ("1 Fahrstreifen gesperrt", "verengt").
   affects_trucks = true.
4. traffic_jam: "Stau", "Im Stillstand", "Stockender Verkehr", "Reisezeitverlust". affects_trucks = true.
5. other: anything else, including warnings that only give a location and an "Ereignisnummer" without
   saying what happens, or hazards like "Fahrbahnschäden". affects_trucks = false unless the text
   clearly says traffic is slowed.

Examples:
- "Abfahrt von der A1: AS Sereetz (aus Richtung Bad Schwartau)", symbols SEPARATE, CLOSED
  -> ramp_closure, affects_trucks false
- "Auffahrt auf die A1: AS Osnabrück-Nord" -> ramp_closure, affects_trucks false
- "A1: Lübeck -> Fehmarn, zwischen AS Bad Schwartau und AS Ratekau", symbols CLOSED, CLOSED, SEPARATE, ...
  "Vollsperrung" -> full_closure, affects_trucks true
- "Unfall, 1 Fahrstreifen gesperrt" -> lane_reduction, affects_trucks true
- "Angespannte Verkehrslage ... Im Stillstand ... Reisezeitverlust: 24 Minuten" -> traffic_jam, true
- "A7: Würzburg -> Ulm, zwischen X und Y, Ereignisnummer: NLNB_..." (nothing else) -> other, false

expected_end: only if the text clearly states an end ("Ende: 28.10.27 um 00:00 Uhr"), as ISO 8601; else null.
summary_en: one plain English sentence a logistics manager understands. Do not invent facts."""


def event_text(e: dict) -> str:
    """Turn one raw API event into the text the LLM reads."""
    p = e["payload"] or {}
    desc = p.get("description") or []
    symbols = (p.get("impact") or {}).get("symbols") or []
    parts = [
        f"Road: {e['road']}  Type: {e['service']}",
        f"Title: {p.get('title', '')}",
        f"Direction: {(p.get('subtitle') or '').strip()}",
        f"Blocked flag: {p.get('isBlocked')}  Future: {p.get('future')}  Start: {p.get('startTimestamp')}",
        f"Lane symbols (left to right): {', '.join(symbols) if symbols else 'n/a'}",
        "Description:",
        *[f"  {line}" for line in desc if str(line).strip()],
    ]
    return "\n".join(parts)


# Guardrail: ramp events are recognisable by fixed phrases. A pattern decides these, not the LLM.
# (Eval showed llama3.1:8b labels most of them full_closure because the lane symbols say CLOSED.)
RAMP_TEXT = re.compile(r"(Abfahrt von|Auffahrt auf|Von Auffahrt|Zufahrtsstra(ß|ss)e)", re.IGNORECASE)
RAMP_DIRECTION = re.compile(r"^(AS|AD|AK)\b.*\(aus Richtung", re.IGNORECASE)


def is_ramp_event(e: dict) -> bool:
    p = e["payload"] or {}
    desc = " ".join(str(x) for x in (p.get("description") or []))
    direction = (p.get("subtitle") or "").strip()
    return bool(RAMP_TEXT.search(desc) or RAMP_DIRECTION.search(direction))


def ramp_summary(e: dict) -> str:
    """Plain, correct summary for ramp events (used when the guardrail overrides the LLM)."""
    p = e["payload"] or {}
    where = (p.get("subtitle") or "").strip() or p.get("title", "")
    return f"Ramp closure only ({where}); the {e['road']} main carriageway stays open for through-traffic."


def to_ts(value: str | None):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None                                      # unparseable date -> stored as unknown


def pending(conn) -> list[dict]:
    """Current events that have no classification yet, or whose text changed since."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            select e.road, e.service, e.identifier, e.payload, c.text_hash as old_hash
            from raw.road_events e
            left join agent.road_event_classifications c using (road, service, identifier)
            where e.last_seen > now() - interval '1 day'
            order by e.last_seen desc""")
        rows = cur.fetchall()
    out = []
    for r in rows:
        text = event_text(r)
        h = hashlib.sha256((PROMPT_VERSION + text).encode()).hexdigest()[:16]
        if h != r["old_hash"]:
            r["text"], r["text_hash"] = text, h
            out.append(r)
    return out


def run(limit: int = BATCH_LIMIT) -> dict:
    ok = failed = 0
    with psycopg.connect(DATABASE_URL) as conn:
        todo = pending(conn)
        for e in todo[:limit]:
            try:
                c = chat_json(SYSTEM, e["text"], RoadEventClass, "classify_road_event", PROMPT_VERSION)
            except LLMError as err:
                failed += 1
                print(f"  FAILED {e['road']} {e['identifier'][:30]}: {err}")
                continue
            if is_ramp_event(e) and c.impact != "ramp_closure":   # guardrail overrides the LLM
                c.impact, c.affects_trucks = "ramp_closure", False
                c.summary_en = ramp_summary(e)                     # the LLM's text described a full closure
                overridden = " (guardrail: ramp)"
            else:
                overridden = ""
            conn.execute("""
                insert into agent.road_event_classifications
                    (road, service, identifier, text_hash, impact, affects_trucks, expected_end,
                     summary_en, provider, model, prompt_version)
                values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                on conflict (road, service, identifier) do update set
                    text_hash = excluded.text_hash, impact = excluded.impact,
                    affects_trucks = excluded.affects_trucks, expected_end = excluded.expected_end,
                    summary_en = excluded.summary_en, provider = excluded.provider,
                    model = excluded.model, prompt_version = excluded.prompt_version,
                    classified_at = now()""",
                (e["road"], e["service"], e["identifier"], e["text_hash"], c.impact, c.affects_trucks,
                 to_ts(c.expected_end), c.summary_en, PROVIDER, MODEL, PROMPT_VERSION))
            conn.commit()
            ok += 1
            print(f"  {c.impact:<15} trucks={str(c.affects_trucks):<5} {e['road']:<4} {c.summary_en}{overridden}")
    return {"pending": len(todo), "classified": ok, "failed": failed}


if __name__ == "__main__":
    print(f"Classifying with {PROVIDER} / {MODEL} ...")
    print(run())
