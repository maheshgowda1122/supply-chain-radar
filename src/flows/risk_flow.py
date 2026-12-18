"""Step 9: run the risk engine every 15 minutes."""
from prefect import flow, get_run_logger, task

from src.risk_engine import run


@task(retries=1, retry_delay_seconds=60)
def evaluate() -> dict:
    result = run()
    logger = get_run_logger()
    logger.info("Open signals: %d (new %d, still open %d, resolved %d) by rule: %s",
                result["open"], result["new"], result["still_open"], result["resolved"],
                result["by_rule"] or "-")
    for s in result["signals"]:
        logger.info("[%s] %s %s %s value=%s threshold=%s", s["severity"].upper(), s["client_id"],
                    s["rule"], s["subject"][:40], s["value"], s["threshold"])
    return {k: v for k, v in result.items() if k != "signals"}


@flow(name="risk_flow")
def risk_flow() -> dict:
    return evaluate()
