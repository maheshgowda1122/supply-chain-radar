"""Step 5a: Autobahn closures + warnings as a Prefect flow (every 10 minutes)."""
from prefect import flow, get_run_logger, task

from src.autobahn import fetch_all, load_rows


@task(retries=3, retry_delay_seconds=60)
def extract() -> list[dict]:
    rows = fetch_all()
    get_run_logger().info("Fetched %d road events", len(rows))
    return rows


@task
def validate(rows: list[dict]) -> list[dict]:
    logger = get_run_logger()
    if not rows:
        # Unlike water levels, zero events CAN be real (a quiet night) - warn, don't fail.
        logger.warning("No road events returned - unusual, check the API if this repeats.")
    good = [r for r in rows if r["identifier"]]
    missing_coords = sum(1 for r in good if r["lat"] is None)
    if missing_coords:
        logger.warning("%d events have no coordinates (can't be mapped later)", missing_coords)
    blocked = sum(1 for r in good if r["is_blocked"])
    logger.info("%d events, %d currently blocked", len(good), blocked)
    return good


@task(retries=2, retry_delay_seconds=30)
def load(rows: list[dict]) -> int:
    new, updated = load_rows(rows)
    get_run_logger().info("Inserted %d new events, refreshed %d known ones", new, updated)
    return new


@flow(name="autobahn_flow")
def autobahn_flow() -> int:
    return load(validate(extract()))
