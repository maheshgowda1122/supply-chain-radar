"""Step 5b: GDELT news events as a Prefect flow (every 15 minutes, reading the last hour)."""
from datetime import datetime, timedelta, timezone

from prefect import flow, get_run_logger, task

from src.gdelt import fetch_recent, load_rows


@task(retries=3, retry_delay_seconds=60)
def extract() -> tuple[list[str], int, list[dict]]:
    files, total, rows = fetch_recent(windows=4)
    get_run_logger().info("Read %d files (%s): %d events worldwide, %d kept",
                          len(files), ", ".join(f[:12] for f in files), total, len(rows))
    return files, total, rows


@task
def validate(result: tuple[list[str], int, list[dict]]) -> list[dict]:
    logger = get_run_logger()
    files, total, rows = result
    if total == 0:
        raise ValueError("GDELT files were empty - stopping so we notice.")
    newest = max(datetime.strptime(f[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc) for f in files)
    age = datetime.now(timezone.utc) - newest
    if age > timedelta(hours=2):
        logger.warning("Newest available GDELT file is %s old - feed may be delayed", age)
    # Zero kept events is normal: most hours have no strike in our countries.
    return rows


@task(retries=2, retry_delay_seconds=30)
def load(rows: list[dict]) -> int:
    new = load_rows(rows)
    get_run_logger().info("Inserted %d new events (rest already stored)", new)
    return new


@flow(name="gdelt_flow")
def gdelt_flow() -> int:
    return load(validate(extract()))
