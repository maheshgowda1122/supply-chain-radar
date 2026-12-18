# Supply Chain Disruption Radar

Live risk monitoring for German logistics routes: Rhine water levels, port congestion,
Autobahn closures and news, with an LLM agent that explains each risk.

Status: work in progress.

## Run locally
    docker compose up -d
    python3.12 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env
    python src/check_db.py
