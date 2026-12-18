"""Steps 2-3: fetch current Rhine water levels and store them in raw.water_levels.

Source: PEGELONLINE (Wasserstraßen- und Schifffahrtsverwaltung des Bundes).
No API key needed. Each gauge reports a new value every 15 minutes.
"""
import os

import httpx
import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")

URL = "https://www.pegelonline.wsv.de/webservices/rest-api/v2/stations.json"
PARAMS = {
    "waters": "RHEIN",                    # only gauges on the Rhine
    "includeTimeseries": "true",          # include the list of measurements per station
    "includeCurrentMeasurement": "true",  # include the latest value of each measurement
}

INSERT_SQL = """
    INSERT INTO raw.water_levels (station, measured_at, level_cm, payload)
    VALUES (%(station)s, %(measured_at)s, %(level_cm)s, %(payload)s)
    ON CONFLICT (station, measured_at) DO NOTHING
"""


def fetch_stations() -> list[dict]:
    """EXTRACT: call the API and return the list of stations (parsed JSON)."""
    response = httpx.get(URL, params=PARAMS, timeout=30)
    response.raise_for_status()           # stop with an error if the API returned 4xx/5xx
    return response.json()


def extract_water_levels(stations: list[dict]) -> list[dict]:
    """TRANSFORM: keep only what we need, plus the original JSON as payload."""
    rows = []
    for station in stations:
        for ts in station.get("timeseries", []):
            if ts.get("shortname") != "W":   # W = Wasserstand (water level); Q = discharge
                continue
            m = ts.get("currentMeasurement")
            if not m:                        # some gauges have no recent value
                continue
            rows.append({
                "station": station["shortname"],
                "km": station.get("km"),
                "measured_at": m["timestamp"],
                "level_cm": m["value"],
                "state": m.get("stateMnwMhw", "unknown"),
                "payload": Jsonb(station),   # keep everything the API sent
            })
    return rows


def load_rows(rows: list[dict]) -> int:
    """LOAD: insert rows; duplicates are skipped. Returns how many were new."""
    inserted = 0
    with psycopg.connect(DATABASE_URL) as conn:   # commits automatically at the end
        with conn.cursor() as cur:
            for row in rows:
                cur.execute(INSERT_SQL, row)
                inserted += cur.rowcount           # 1 if inserted, 0 if it was a duplicate
    return inserted


if __name__ == "__main__":
    stations = fetch_stations()
    rows = extract_water_levels(stations)
    rows.sort(key=lambda r: r["km"] or 0)  # upstream (Switzerland) to downstream (NL)

    print(f"{len(stations)} stations on the Rhine, {len(rows)} with a current water level\n")
    print(f"{'STATION':<22}{'KM':>7}  {'MEASURED AT':<26}{'LEVEL':>8}  STATE")
    for r in rows:
        marker = "  <-- key gauge for barges" if r["station"] == "KAUB" else ""
        print(f"{r['station']:<22}{r['km'] or 0:>7.1f}  {r['measured_at']:<26}"
              f"{r['level_cm']:>6.0f}cm  {r['state']}{marker}")

    new = load_rows(rows)
    print(f"\nSaved to raw.water_levels: {new} new rows, {len(rows) - new} already stored (skipped)")
