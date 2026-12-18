"""Step 11: turn new HIGH/MEDIUM risk signals into written alerts every 15 minutes."""
from prefect import flow, get_run_logger, task

from src.agent.graph import run


@task
def write_alerts() -> dict:
    result = run()
    get_run_logger().info("Alerts written: %s", result)
    return result


@flow(name="agent_flow")
def agent_flow() -> dict:
    return write_alerts()
