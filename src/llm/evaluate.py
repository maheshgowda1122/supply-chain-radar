"""Step 10: measure the classifier against YOUR labels.

1) python -m src.llm.evaluate export   -> labels/road_events_to_label.csv  (50 events, LLM answer hidden)
2) open the CSV, fill the columns human_impact and human_affects_trucks, save as labels/road_events_labels.csv
3) python -m src.llm.evaluate score    -> accuracy + where the model and you disagree
"""
import csv
import os
import sys
from collections import Counter
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

from src.llm.classify_roads import event_text

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")
LABELS = Path(__file__).resolve().parents[2] / "labels"
TO_LABEL = LABELS / "road_events_to_label.csv"
LABELED = LABELS / "road_events_labels.csv"
IMPACTS = ["full_closure", "lane_reduction", "ramp_closure", "traffic_jam", "other"]


def export(n: int = 50):
    with psycopg.connect(DATABASE_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""
            select e.road, e.service, e.identifier, e.payload
            from raw.road_events e
            join agent.road_event_classifications c using (road, service, identifier)
            order by md5(e.identifier) limit %s""", (n,))      # stable pseudo-random sample
        rows = cur.fetchall()
    LABELS.mkdir(exist_ok=True)
    with TO_LABEL.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["road", "service", "identifier", "event_text", "human_impact", "human_affects_trucks"])
        for r in rows:
            w.writerow([r["road"], r["service"], r["identifier"], event_text(r), "", ""])
    print(f"Wrote {len(rows)} events to {TO_LABEL}")
    print(f"Fill human_impact with one of: {', '.join(IMPACTS)}")
    print("Fill human_affects_trucks with true/false. Save as labels/road_events_labels.csv")


def score():
    if not LABELED.exists():
        print(f"No labels yet: {LABELED.name} not found.")
        print(f"Label {TO_LABEL.name} first, then save it as {LABELED.name} in the labels/ folder.")
        return
    with LABELED.open(encoding="utf-8-sig") as f:      # -sig: Excel/Numbers sometimes add a BOM
        sample = f.read(2048)
        f.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=",;")   # Numbers/Excel in Germany use ';'
        labels = {(r["road"], r["service"], r["identifier"]): r
                  for r in csv.DictReader(f, dialect=dialect)
                  if (r.get("human_impact") or "").strip()}
    with psycopg.connect(DATABASE_URL) as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""select road, service, identifier, impact, affects_trucks, summary_en, model
                       from agent.road_event_classifications""")
        preds = {(r["road"], r["service"], r["identifier"]): r for r in cur.fetchall()}
    pairs = [(labels[k], preds[k]) for k in labels if k in preds]
    if not pairs:
        print("No labeled events matched. Did you fill human_impact and save the file?")
        return
    impact_ok = sum(h["human_impact"].strip() == p["impact"] for h, p in pairs)
    trucks_ok = sum(h["human_affects_trucks"].strip().lower() == str(p["affects_trucks"]).lower()
                    for h, p in pairs)
    n = len(pairs)
    print(f"Model: {pairs[0][1]['model']}   labeled events: {n}")
    print(f"impact accuracy:          {impact_ok}/{n} = {impact_ok / n:.0%}")
    print(f"affects_trucks accuracy:  {trucks_ok}/{n} = {trucks_ok / n:.0%}")
    confusion = Counter((h["human_impact"].strip(), p["impact"]) for h, p in pairs
                        if h["human_impact"].strip() != p["impact"])
    if confusion:
        print("\nMost common disagreements (you -> model):")
        for (h, p), c in confusion.most_common(8):
            print(f"  {h:<15} -> {p:<15} x{c}")


if __name__ == "__main__":
    {"export": export, "score": score}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__))()
