"""Step 5a: fetch closures and warnings for key freight Autobahns.

Source: Autobahn GmbH des Bundes (verkehr.autobahn.de). No API key needed.
Run alone for a quick look:  python -m src.autobahn
"""
import os

import httpx
import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")

BASE = "https://verkehr.autobahn.de/o/autobahn"
ROADS = ["A1", "A3", "A7", "A61"]       # main truck corridors to/from Hamburg, Rhine, Ruhr
SERVICES = ["closure", "warning"]       # closure = Sperrung, warning = jams/accidents/hazards

UPSERT_SQL = """
    INSERT INTO raw.road_events
        (road, service, identifier, title, subtitle, is_blocked, is_future,
         start_ts, lat, lon, payload)
    VALUES
        (%(road)s, %(service)s, %(identifier)s, %(title)s, %(subtitle)s, %(is_blocked)s,
         %(is_future)s, %(start_ts)s, %(lat)s, %(lon)s, %(payload)s)
    ON CONFLICT (road, service, identifier) DO UPDATE
        SET last_seen  = now(),
            is_blocked = EXCLUDED.is_blocked,
            is_future  = EXCLUDED.is_future,
            payload    = EXCLUDED.payload
    RETURNING (xmax = 0) AS inserted
"""


def to_bool(value) -> bool | None:
    """The API sends booleans sometimes as true/false, sometimes as "true"/"false"."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() == "true"
    return None


def fetch_events(client: httpx.Client, road: str, service: str) -> list[dict]:
    """EXTRACT: one API call, e.g. .../A1/services/closure -> {"closure": [ ... ]}"""
    response = client.get(f"{BASE}/{road}/services/{service}", timeout=30)
    response.raise_for_status()
    return response.json().get(service, [])


def to_row(road: str, service: str, item: dict) -> dict:
    """TRANSFORM: pick the fields we need, keep the rest in payload."""
    coord = item.get("coordinate") or {}
    return {
        "road": road,
        "service": service,
        "identifier": item["identifier"],
        "title": item.get("title"),
        "subtitle": (item.get("subtitle") or "").strip(),
        "is_blocked": to_bool(item.get("isBlocked")),
        "is_future": to_bool(item.get("future")),
        "start_ts": item.get("startTimestamp"),        # may be None
        "lat": float(coord["lat"]) if coord.get("lat") is not None else None,
        "lon": float(coord["long"]) if coord.get("long") is not None else None,
        "payload": Jsonb(item),
    }


def fetch_all() -> list[dict]:
    rows = []
    with httpx.Client() as client:                    # reuse one connection for all calls
        for road in ROADS:
            for service in SERVICES:
                for item in fetch_events(client, road, service):
                    rows.append(to_row(road, service, item))
    return rows


def load_rows(rows: list[dict]) -> tuple[int, int]:
    """LOAD: insert new events, refresh last_seen on known ones. Returns (new, updated)."""
    new = updated = 0
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            for row in rows:
                cur.execute(UPSERT_SQL, row)
                if cur.fetchone()[0]:
                    new += 1
                else:
                    updated += 1
    return new, updated


if __name__ == "__main__":
    rows = fetch_all()
    print(f"{len(rows)} events on {', '.join(ROADS)}\n")
    for r in rows[:15]:
        flag = "BLOCKED" if r["is_blocked"] else ("planned" if r["is_future"] else "active")
        print(f"{r['service']:<8} {flag:<8} {r['title']}  ({r['subtitle']})")
    new, updated = load_rows(rows)
    print(f"\nSaved to raw.road_events: {new} new, {updated} already known (last_seen updated)")
