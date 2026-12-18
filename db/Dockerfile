# PostGIS for ARM servers (Oracle Ampere). The official postgres image already has the
# PostgreSQL apt repository, so PostGIS is one package away - and it builds for any CPU.
FROM postgres:16
RUN apt-get update \
 && apt-get install -y --no-install-recommends postgresql-16-postgis-3 \
 && rm -rf /var/lib/apt/lists/*
