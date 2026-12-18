"""Step 7: rebuild the dbt models (staging -> core -> marts) and run all tests, every 15 minutes.

If a dbt test fails, this flow fails -> red in the Prefect UI -> you notice bad data early.
"""
import subprocess
import sys
from pathlib import Path

from prefect import flow, get_run_logger, task

DBT_DIR = Path(__file__).resolve().parents[2] / "dbt"          # <project>/dbt
DBT = str(Path(sys.executable).with_name("dbt"))               # the dbt inside .venv


def run_dbt(*args: str) -> str:
    result = subprocess.run(
        [DBT, *args, "--profiles-dir", "."],
        cwd=DBT_DIR, capture_output=True, text=True,
    )
    output = result.stdout + result.stderr
    if result.returncode != 0:
        raise RuntimeError(f"dbt {' '.join(args)} failed:\n{output[-3000:]}")
    return output


@task
def build() -> str:
    output = run_dbt("build")
    summary = next((line for line in output.splitlines() if "PASS=" in line), "no summary line")
    get_run_logger().info(summary.strip())
    return summary


@flow(name="dbt_flow")
def dbt_flow() -> str:
    return build()
