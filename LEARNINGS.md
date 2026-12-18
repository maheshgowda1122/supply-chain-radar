# Learnings
One line per problem solved.

- Typing `install Homebrew` runs macOS's built-in `install` tool; Homebrew needs its official install script from brew.sh.
- Gauge levels (cm) can't be compared between stations: each gauge has its own zero point, so thresholds must be per gauge (Rust 78 cm is normal, Kaub 78 cm is low water).
- URLs with `&` are for the browser; in zsh, `&` is a shell operator and causes "parse error".
- GDELT country codes are FIPS, not ISO: Germany = GM, Switzerland = SZ.
- GDELT's lastupdate.txt can list a file before it is uploaded (404). Fix: fall back to the previous 15-min file instead of failing.
- aisstream.io closed new sign-ups mid-project. Lesson: free data sources can disappear, so design sources to be replaceable (src/ais_sources.py registry + AIS_SOURCE setting).
- Freshness checks caught a real outage (serve_all had stopped -> road_events went stale). Frequent data gets "no older than X" checks; rare events (GDELT strikes) are monitored via flow runs instead.
- Long-running processes keep old code in memory: restart serve_all after changing flows.
- Moved the Python services into Docker (Dockerfile + compose): one `docker compose up -d --build` replaces 4 terminal windows; `restart: unless-stopped` restarts crashed services; inside Docker the DB host is the service name `db`, not localhost.
- First live risk run gave 10 road signals, mostly long-running roadworks (since 2023) rated MEDIUM -> alert fatigue. Tuned: blocked=HIGH, live warnings or closures <7 days old=MEDIUM, old roadworks/planned=LOW.
- LLM eval v1: 62% impact accuracy. All 18 errors were the same: ramp closures read as full closures (lane symbols describe the ramp). Fixed the prompt with an ordered rule list + examples (road-v2) and re-measured.
- Guardrail fixed the ramp category but kept the LLM's wrong summary ("A1 fully closed in both directions") -> misleading. When a guardrail overrides the LLM, it must also replace every field derived from the wrong answer.
- A full closure starting tonight on the client's route was LOW because it was "planned". Planned full closures within 24 h are now MEDIUM - that is the early warning.
