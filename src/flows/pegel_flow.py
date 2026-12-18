"""Step 4: the PEGELONLINE pipeline as a scheduled Prefect flow.

extract -> validate -> load, every 15 minutes, with retries and logs.
Run from the project root:  python -m src.flows.pegel_flow
"""
from datetime import datetime, timedelta, timezone

from prefect import flow, get_run_logger, task

from src.pegel import extract_water_levels, fetch_stations, load_rows

MAX_AGE = timedelta(hours=3)          # readings older than this are suspicious
LEVEL_RANGE_CM = (-100, 1500)         # anything outside is almost surely a data error


@task(retries=3, retry_delay_seconds=60)
def extract() -> list[dict]:
    """Call the API. If it fails (network, 5xx), Prefect retries 3x, 1 min apart."""
    logger = get_run_logger()
    stations = fetch_stations()
    rows = extract_water_levels(stations)
    logger.info("Fetched %d stations, %d water-level readings", len(stations), len(rows))
    return rows


@task
def validate(rows: list[dict]) -> list[dict]:
    """Basic data-quality checks before anything touches the database."""
    logger = get_run_logger()
    if not rows:
        raise ValueError("API returned no water levels - stopping so we notice.")

    now = datetime.now(timezone.utc)
    good = []
    for r in rows:
        measured = datetime.fromisoformat(r["measured_at"])
        if not (LEVEL_RANGE_CM[0] <= r["level_cm"] <= LEVEL_RANGE_CM[1]):
            logger.warning("Dropping %s: implausible level %s cm", r["station"], r["level_cm"])
            continue
        if now - measured > MAX_AGE:
            logger.warning("Stale reading at %s: measured %s", r["station"], r["measured_at"])
            # stale is still real data -> keep it, but we've logged it
        good.append(r)

    kaub = next((r for r in good if r["station"] == "KAUB"), None)
    if kaub is None:
        logger.warning("KAUB missing from this run - the key gauge for the risk engine!")
    else:
        logger.info("KAUB: %s cm at %s", kaub["level_cm"], kaub["measured_at"])
    return good


@task(retries=2, retry_delay_seconds=30)
def load(rows: list[dict]) -> int:
    """Insert into raw.water_levels; duplicates are skipped by ON CONFLICT."""
    logger = get_run_logger()
    new = load_rows(rows)
    logger.info("Inserted %d new rows, skipped %d duplicates", new, len(rows) - new)
    return new


@flow(name="pegel_flow", log_prints=True)
def pegel_flow() -> int:
    rows = extract()
    good = validate(rows)
    return load(good)


if __name__ == "__main__":
    # serve() keeps this process running and starts the flow every 15 minutes.
    pegel_flow.serve(name="pegel-every-15-min", interval=timedelta(minutes=15))
