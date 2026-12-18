"""Step 10: classify new/changed Autobahn events with the LLM every 10 minutes."""
from prefect import flow, get_run_logger, task

from src.llm.classify_roads import run


@task
def classify() -> dict:
    result = run()
    get_run_logger().info("LLM classification: %s", result)
    return result


@flow(name="classify_flow")
def classify_flow() -> dict:
    return classify()
