"""Step 8: load client configs (clients/*.yaml) into the database.

Usage:  python -m src.onboard            # all clients
        python -m src.onboard rheinchem_demo
Each YAML is VALIDATED first (pydantic). A broken config is rejected with a clear message,
and nothing is written - a bad onboarding must never break a running client.
"""
import json
import os
import sys
from pathlib import Path
from typing import Literal

import psycopg
import yaml
from dotenv import load_dotenv
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, ValidationError, model_validator

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")
CLIENTS_DIR = Path(__file__).resolve().parents[1] / "clients"


class Facility(BaseModel):
    name: str
    kind: Literal["plant", "terminal", "warehouse", "port"]
    lon: float = Field(ge=-180, le=180)
    lat: float = Field(ge=-90, le=90)


class Route(BaseModel):
    name: str
    mode: Literal["barge", "truck", "sea"]
    waypoints: list[tuple[float, float]] = Field(min_length=2)
    key_gauge: str | None = None
    low_water_threshold_cm: float | None = None
    port_area: str | None = None
    max_ships_at_anchor: int | None = None
    roads: list[str] = []
    buffer_km: float = 5

    @model_validator(mode="after")
    def required_fields_per_mode(self):
        # Each transport mode needs the settings its risk rule uses.
        if self.mode == "barge" and (not self.key_gauge or self.low_water_threshold_cm is None):
            raise ValueError(f"barge route '{self.name}' needs key_gauge and low_water_threshold_cm")
        if self.mode == "truck" and not self.roads:
            raise ValueError(f"truck route '{self.name}' needs roads, e.g. [A61]")
        if self.mode == "sea" and (not self.port_area or self.max_ships_at_anchor is None):
            raise ValueError(f"sea route '{self.name}' needs port_area and max_ships_at_anchor")
        return self


class Alerts(BaseModel):
    channels: list[Literal["ntfy", "teams", "email", "api"]] = Field(min_length=1)
    news_radius_km: float = 50


class Client(BaseModel):
    client_id: str = Field(pattern=r"^[a-z0-9_]+$")
    name: str
    alerts: Alerts
    facilities: list[Facility] = []
    routes: list[Route] = Field(min_length=1)


def linestring(points) -> str:
    return json.dumps({"type": "LineString", "coordinates": [list(p) for p in points]})


def onboard(client: Client, raw: dict, conn: psycopg.Connection) -> None:
    """Replace this client's config in ONE transaction: all or nothing."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("""
            INSERT INTO core.clients (client_id, name, alert_channels, news_radius_km, config)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (client_id) DO UPDATE SET
                name = EXCLUDED.name, alert_channels = EXCLUDED.alert_channels,
                news_radius_km = EXCLUDED.news_radius_km, config = EXCLUDED.config,
                updated_at = now()
        """, (client.client_id, client.name, client.alerts.channels,
              client.alerts.news_radius_km, Jsonb(raw)))
        # Simple + safe: remove old routes/facilities, insert the current ones.
        cur.execute("DELETE FROM core.client_routes WHERE client_id = %s", (client.client_id,))
        cur.execute("DELETE FROM core.client_facilities WHERE client_id = %s", (client.client_id,))
        for r in client.routes:
            cur.execute("""
                INSERT INTO core.client_routes
                    (client_id, route_name, mode, key_gauge, low_water_threshold_cm,
                     port_area, max_ships_at_anchor, roads, buffer_km, geom)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,
                        ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))
            """, (client.client_id, r.name, r.mode, r.key_gauge, r.low_water_threshold_cm,
                  r.port_area, r.max_ships_at_anchor, r.roads or None, r.buffer_km,
                  linestring(r.waypoints)))
        for f in client.facilities:
            cur.execute("""
                INSERT INTO core.client_facilities (client_id, name, kind, geom)
                VALUES (%s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326))
            """, (client.client_id, f.name, f.kind, f.lon, f.lat))


def main(only: list[str]) -> int:
    files = sorted(CLIENTS_DIR.glob("*.yaml"))
    if only:
        files = [f for f in files if f.stem in only]
    if not files:
        print("No client files found.")
        return 1
    failed = 0
    with psycopg.connect(DATABASE_URL) as conn:
        for path in files:
            raw = yaml.safe_load(path.read_text())
            try:
                client = Client.model_validate(raw)
            except ValidationError as err:
                failed += 1
                print(f"REJECTED {path.name}:\n{err}\n")
                continue
            onboard(client, raw, conn)
            print(f"OK  {client.client_id:<16} {len(client.routes)} routes, "
                  f"{len(client.facilities)} facilities, alerts via {', '.join(client.alerts.channels)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
