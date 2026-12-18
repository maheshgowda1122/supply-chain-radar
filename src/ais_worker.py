"""Step 6: the streaming worker. Runs forever: listen -> filter -> downsample -> buffer -> save.

Run from the project root:  caffeinate -i python -m src.ais_worker
Stop with Ctrl+C (the buffer is saved before exit).
"""
import asyncio
import os
import time
from datetime import datetime, timezone

import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

from src.ais_sources import SOURCES

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")
SOURCE = os.getenv("AIS_SOURCE", "digitraffic")

# Watch areas = bounding boxes (lat_min, lat_max, lon_min, lon_max) around port approaches.
# Ships waiting outside a port at anchor = congestion.
AREAS = {
    "HELSINKI":     (60.05, 60.25, 24.80, 25.30),   # Helsinki South + Vuosaari harbours
    "HAMINAKOTKA":  (60.30, 60.55, 26.75, 27.25),   # Finland's biggest cargo port
    "TURKU":        (60.25, 60.50, 21.70, 22.30),   # Turku + Naantali
}

FLUSH_EVERY_S = 10        # empty the buffer into the DB every 10 seconds
KEEP_EVERY_S = 120        # downsample: keep 1 position per ship per 2 minutes...
                          # ...unless its navigation status changed (e.g. dropped anchor)

INSERT_SQL = """
    INSERT INTO raw.ais_messages
        (source, mmsi, ts, lat, lon, sog, cog, heading, nav_stat, area, payload)
    VALUES
        (%(source)s, %(mmsi)s, %(ts)s, %(lat)s, %(lon)s, %(sog)s, %(cog)s, %(heading)s,
         %(nav_stat)s, %(area)s, %(payload)s)
    ON CONFLICT (source, mmsi, ts) DO NOTHING
"""


def find_area(lat: float, lon: float) -> str | None:
    """FILTER: which watch box is this position in? None = not interesting."""
    for name, (lat_min, lat_max, lon_min, lon_max) in AREAS.items():
        if lat_min <= lat <= lat_max and lon_min <= lon <= lon_max:
            return name
    return None


class Worker:
    def __init__(self):
        self.buffer: list[dict] = []
        self.last_kept: dict[int, tuple[float, int | None]] = {}   # mmsi -> (time, nav_stat)
        self.stats = {"received": 0, "in_area": 0, "kept": 0, "saved": 0}

    def should_keep(self, msg: dict) -> bool:
        """DOWNSAMPLE: one position per ship every KEEP_EVERY_S, or on a status change."""
        now = msg["ts"].timestamp()
        last = self.last_kept.get(msg["mmsi"])
        if last is None or now - last[0] >= KEEP_EVERY_S or msg["nav_stat"] != last[1]:
            self.last_kept[msg["mmsi"]] = (now, msg["nav_stat"])
            return True
        return False

    async def listen(self):
        """Consume the stream forever; reconnect with backoff if the connection drops."""
        stream_fn = SOURCES[SOURCE]
        backoff = 5
        while True:
            try:
                print(f"Connecting to {SOURCE} ...")
                async for msg in stream_fn():
                    backoff = 5                                   # connected fine -> reset
                    self.stats["received"] += 1
                    area = find_area(msg["lat"], msg["lon"])
                    if area is None:
                        continue
                    self.stats["in_area"] += 1
                    if not self.should_keep(msg):
                        continue
                    msg["area"] = area
                    msg["payload"] = Jsonb(msg["payload"])
                    self.buffer.append(msg)                       # BUFFER
                    self.stats["kept"] += 1
            except asyncio.CancelledError:
                raise
            except Exception as err:                              # network drop, server restart...
                print(f"Stream error: {err!r} -> reconnecting in {backoff}s")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 300)                   # 5, 10, 20 ... max 5 min

    async def flush(self, conn: psycopg.AsyncConnection):
        """SAVE: write the whole buffer in one batch."""
        if not self.buffer:
            return
        batch, self.buffer = self.buffer, []                     # swap: new messages go to a fresh list
        async with conn.cursor() as cur:
            await cur.executemany(INSERT_SQL, batch)
        await conn.commit()
        self.stats["saved"] += len(batch)

    async def flush_loop(self):
        last_report = time.monotonic()
        async with await psycopg.AsyncConnection.connect(DATABASE_URL) as conn:
            try:
                while True:
                    await asyncio.sleep(FLUSH_EVERY_S)
                    await self.flush(conn)
                    if time.monotonic() - last_report >= 60:      # status line once a minute
                        s = self.stats
                        print(f"{datetime.now(timezone.utc):%H:%M:%S} UTC | received {s['received']:,} | "
                              f"in areas {s['in_area']:,} | kept {s['kept']:,} | saved {s['saved']:,} | "
                              f"ships tracked {len(self.last_kept):,}")
                        last_report = time.monotonic()
            finally:
                await self.flush(conn)                            # save what's left on Ctrl+C
                print(f"Final flush done. Saved {self.stats['saved']:,} positions in total.")

    async def run(self):
        print(f"AIS worker: source={SOURCE}, areas={', '.join(AREAS)}")
        await asyncio.gather(self.listen(), self.flush_loop())   # both run at the same time


if __name__ == "__main__":
    try:
        asyncio.run(Worker().run())
    except KeyboardInterrupt:
        print("Stopped.")
