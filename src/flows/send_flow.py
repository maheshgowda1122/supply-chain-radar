"""Step 13: deliver approved alerts every 5 minutes."""
from prefect import flow, get_run_logger, task

from src.alerts.sender import run


@task(retries=1, retry_delay_seconds=60)
def deliver() -> dict:
    result = run()
    get_run_logger().info("Deliveries: %s", result)
    return result


@flow(name="send_flow")
def send_flow() -> dict:
    return deliver()
