# ADR 0001 · PostgreSQL + PostGIS as the single store

**Decision:** one PostgreSQL 16 database with PostGIS for raw data, models, config and agent output.

**Why:** every question is geographic ("closure within 5 km of the route", "strike within 50 km of the plant",
"ship inside the port box"). PostGIS answers these in SQL (`ST_DWithin`, `ST_Distance` on `geography`).
One database keeps the stack small enough for one person to run.

**Alternatives:** TimescaleDB (not on AWS RDS, not needed at this volume); separate stores (extra moving parts
with no benefit at ~50 MB/day).

**Consequences:** time partitioning would be needed at much larger scale.
