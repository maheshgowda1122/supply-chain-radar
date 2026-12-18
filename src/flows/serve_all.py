"""Serve every pipeline from ONE process, each on its own schedule.

Run from the project root:  caffeinate -i python -m src.flows.serve_all
"""
from datetime import timedelta

from prefect import serve

from src.flows.agent_flow import agent_flow
from src.flows.autobahn_flow import autobahn_flow
from src.flows.classify_flow import classify_flow
from src.flows.dbt_flow import dbt_flow
from src.flows.gdelt_flow import gdelt_flow
from src.flows.pegel_flow import pegel_flow
from src.flows.risk_flow import risk_flow
from src.flows.send_flow import send_flow

if __name__ == "__main__":
    serve(
        pegel_flow.to_deployment(name="pegel-every-15-min", interval=timedelta(minutes=15)),
        autobahn_flow.to_deployment(name="autobahn-every-10-min", interval=timedelta(minutes=10)),
        gdelt_flow.to_deployment(name="gdelt-every-15-min", interval=timedelta(minutes=15)),
        dbt_flow.to_deployment(name="dbt-build-every-15-min", interval=timedelta(minutes=15)),
        risk_flow.to_deployment(name="risk-every-15-min", interval=timedelta(minutes=15)),
        classify_flow.to_deployment(name="classify-every-10-min", interval=timedelta(minutes=10)),
        agent_flow.to_deployment(name="agent-every-15-min", interval=timedelta(minutes=15)),
        send_flow.to_deployment(name="send-every-5-min", interval=timedelta(minutes=5)),
    )
