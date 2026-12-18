"""Step 10: label road events in the terminal - one keypress per answer, saved after every event.

Run:  make label      (stop any time with q - your progress is kept, run again to continue)
"""
import csv
import os

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

from src.llm.classify_roads import event_text
from src.llm.evaluate import LABELED, LABELS

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")
IMPACT_KEYS = {"1": "full_closure", "2": "lane_reduction", "3": "ramp_closure", "4": "traffic_jam", "5": "other"}
FIELDS = ["road", "service", "identifier", "human_impact", "human_affects_trucks"]
TARGET = 50


def load_done() -> dict:
    if not LABELED.exists():
        return {}
    with LABELED.open(encoding="utf-8-sig") as f:
        return {(r["road"], r["service"], r["identifier"]): r for r in csv.DictReader(f)
                if (r.get("human_impact") or "").strip()}


def save(done: dict):
    LABELS.mkdir(exist_ok=True)
    with LABELED.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(done.values())


def ask(prompt: str, allowed: set[str]) -> str:
    while True:
        ans = input(prompt).strip().lower()
        if ans in allowed:
            return ans
        print(f"   please type one of: {', '.join(sorted(allowed))}")


def main():
    with psycopg.connect(DATABASE_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""select e.road, e.service, e.identifier, e.payload
                       from raw.road_events e
                       join agent.road_event_classifications c using (road, service, identifier)
                       order by md5(e.identifier) limit %s""", (TARGET,))
        events = cur.fetchall()
    done = load_done()
    todo = [e for e in events if (e["road"], e["service"], e["identifier"]) not in done]
    print(f"{len(done)} labeled, {len(todo)} to go.  Keys: impact 1-5, trucks t/f, q = quit and save\n")
    print("  1 full_closure    whole carriageway closed (Vollsperrung, all lanes CLOSED)")
    print("  2 lane_reduction  some lanes closed, traffic passes (Fahrstreifen gesperrt)")
    print("  3 ramp_closure    only an exit/entry closed (Anschlussstelle/Auffahrt/Abfahrt)")
    print("  4 traffic_jam     Stau, stockender Verkehr")
    print("  5 other           anything else\n")
    for i, e in enumerate(todo, 1):
        print("=" * 78)
        print(f"[{len(done) + 1}/{len(events)}]")
        print(event_text(e))
        print("-" * 78)
        a = ask("impact 1-5 (q quits): ", set(IMPACT_KEYS) | {"q"})
        if a == "q":
            break
        t = ask("affects trucks driving through? t/f: ", {"t", "f", "q"})
        if t == "q":
            break
        done[(e["road"], e["service"], e["identifier"])] = {
            "road": e["road"], "service": e["service"], "identifier": e["identifier"],
            "human_impact": IMPACT_KEYS[a], "human_affects_trucks": "true" if t == "t" else "false"}
        save(done)                                     # saved after every single answer
    print(f"\nSaved {len(done)} labels to {LABELED}.  Run `make eval` to score the model.")


if __name__ == "__main__":
    main()
