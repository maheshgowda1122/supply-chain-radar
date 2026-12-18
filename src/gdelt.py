"""Step 5b: fetch the latest 15-minute GDELT events file and keep what matters to us.

GDELT 2.0 publishes a new zipped, tab-separated file every 15 minutes with ~1,000-3,000
news events from the whole world. We filter HARD and EARLY: only events located in
our countries and only event types that can disrupt logistics.
Run alone for a quick look:  python -m src.gdelt
"""
import csv
import io
import os
import zipfile
from datetime import datetime, timedelta, timezone

import httpx
import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")

LASTUPDATE_URL = "http://data.gdeltproject.org/gdeltv2/lastupdate.txt"

COUNTRIES = {"GM", "NL", "SZ", "BE"}   # FIPS codes (not ISO!): Germany, Netherlands, Switzerland, Belgium
# CAMEO event codes. 14 = PROTEST family, which includes:
#   143x strikes and boycotts, 144x blocking passage / blockades, 145x violent protest.
ROOT_CODES = {"14"}

# Column positions in the GDELT 2.0 events file (it has no header row; see the codebook).
COL = {
    "event_id": 0, "sqldate": 1, "actor1_name": 6, "actor2_name": 16,
    "event_code": 26, "event_root_code": 28, "goldstein": 30, "num_mentions": 31,
    "avg_tone": 34, "place_name": 52, "country_code": 53, "lat": 56, "lon": 57,
    "date_added": 59, "source_url": 60,
}
N_COLUMNS = 61

INSERT_SQL = """
    INSERT INTO raw.gdelt_events
        (event_id, event_date, date_added, event_code, event_root_code, goldstein,
         num_mentions, avg_tone, actor1_name, actor2_name, place_name, country_code,
         lat, lon, source_url, source_file, payload)
    VALUES
        (%(event_id)s, %(event_date)s, %(date_added)s, %(event_code)s, %(event_root_code)s,
         %(goldstein)s, %(num_mentions)s, %(avg_tone)s, %(actor1_name)s, %(actor2_name)s,
         %(place_name)s, %(country_code)s, %(lat)s, %(lon)s, %(source_url)s,
         %(source_file)s, %(payload)s)
    ON CONFLICT (event_id) DO NOTHING
"""


def _num(value: str):
    """GDELT uses empty strings for missing numbers."""
    return float(value) if value not in ("", None) else None


def latest_events_url(client: httpx.Client) -> str:
    """lastupdate.txt has 3 lines: 'size md5 url'. The events file ends in .export.CSV.zip"""
    text = client.get(LASTUPDATE_URL, timeout=30).raise_for_status().text
    for line in text.strip().splitlines():
        url = line.split()[-1]
        if url.endswith(".export.CSV.zip"):
            return url
    raise ValueError("No events file listed in lastupdate.txt")


def download_rows(client: httpx.Client, url: str) -> list[list[str]]:
    """EXTRACT: download the zip in memory, unzip, read the tab-separated rows."""
    data = client.get(url, timeout=60).raise_for_status().content
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        with zf.open(zf.namelist()[0]) as f:
            text = io.TextIOWrapper(f, encoding="utf-8", errors="replace")
            return list(csv.reader(text, delimiter="\t"))


def filter_and_transform(raw_rows: list[list[str]], source_file: str) -> list[dict]:
    """TRANSFORM: keep our countries + relevant event types, name the columns."""
    out = []
    for r in raw_rows:
        if len(r) < N_COLUMNS:
            continue                                   # broken line, skip
        if r[COL["country_code"]] not in COUNTRIES:
            continue
        if r[COL["event_root_code"]] not in ROOT_CODES:
            continue
        out.append({
            "event_id": int(r[COL["event_id"]]),
            "event_date": datetime.strptime(r[COL["sqldate"]], "%Y%m%d").date(),
            "date_added": datetime.strptime(r[COL["date_added"]], "%Y%m%d%H%M%S")
                                  .replace(tzinfo=timezone.utc),
            "event_code": r[COL["event_code"]],
            "event_root_code": r[COL["event_root_code"]],
            "goldstein": _num(r[COL["goldstein"]]),
            "num_mentions": int(r[COL["num_mentions"]] or 0),
            "avg_tone": _num(r[COL["avg_tone"]]),
            "actor1_name": r[COL["actor1_name"]] or None,
            "actor2_name": r[COL["actor2_name"]] or None,
            "place_name": r[COL["place_name"]] or None,
            "country_code": r[COL["country_code"]],
            "lat": _num(r[COL["lat"]]),
            "lon": _num(r[COL["lon"]]),
            "source_url": r[COL["source_url"]] or None,
            "source_file": source_file,
            "payload": Jsonb(r),
        })
    return out


def previous_slot_url(url: str) -> str:
    """.../20261218101500.export.CSV.zip -> .../20261218100000.export.CSV.zip (15 min earlier)"""
    base, name = url.rsplit("/", 1)
    stamp = datetime.strptime(name[:14], "%Y%m%d%H%M%S") - timedelta(minutes=15)
    return f"{base}/{stamp:%Y%m%d%H%M%S}{name[14:]}"


def fetch_recent(windows: int = 4) -> tuple[list[str], int, list[dict]]:
    """Read the last `windows` 15-minute files (default 4 = one hour).

    Why not just the newest one? GDELT's publishing delay varies, and lastupdate.txt can
    list a file before it exists (404). Reading a 1-hour window every run means a late or
    missing file is picked up next time. Overlap is harmless: ON CONFLICT skips known events.
    Returns (files read, total events in them, our filtered rows).
    """
    files, total, rows = [], 0, []
    with httpx.Client(follow_redirects=True) as client:
        url = latest_events_url(client)
        for _ in range(windows):
            name = url.rsplit("/", 1)[-1]
            try:
                raw_rows = download_rows(client, url)
                files.append(name)
                total += len(raw_rows)
                rows.extend(filter_and_transform(raw_rows, name))
            except httpx.HTTPStatusError as err:
                if err.response.status_code != 404:
                    raise                       # real errors still fail loudly
                print(f"Not published yet (404): {name} - skipping")
            url = previous_slot_url(url)
    if not files:
        raise ValueError(f"None of the last {windows} GDELT files were available")
    return files, total, rows


def load_rows(rows: list[dict]) -> int:
    """LOAD: insert; events already stored are skipped."""
    inserted = 0
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            for row in rows:
                cur.execute(INSERT_SQL, row)
                inserted += cur.rowcount
    return inserted


if __name__ == "__main__":
    files, total, rows = fetch_recent()
    print(f"Files read: {', '.join(files)}")
    print(f"{total} events worldwide -> {len(rows)} kept (DE/NL/CH/BE, protest/strike/blockade)\n")
    for r in rows[:15]:
        print(f"{r['event_code']:<5} {r['country_code']}  {r['place_name']!s:<40} "
              f"mentions={r['num_mentions']:<3} {r['source_url']}")
    print(f"\nSaved to raw.gdelt_events: {load_rows(rows)} new rows")
