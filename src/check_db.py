"""Step 1 check: can Python reach the database?"""
import os

import psycopg
from dotenv import load_dotenv

load_dotenv()
url = os.getenv("DATABASE_URL", "postgresql://radar:radar@localhost:5432/radar")

with psycopg.connect(url) as conn:
    print("PostGIS version:", conn.execute("SELECT PostGIS_Version();").fetchone()[0])
    schemas = conn.execute(
        "SELECT schema_name FROM information_schema.schemata "
        "WHERE schema_name IN ('raw','staging','core','marts','agent') ORDER BY 1;"
    ).fetchall()
    print("Schemas:", [s[0] for s in schemas])
