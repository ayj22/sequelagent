"""Build the demo data when the app starts somewhere `make data` was never run, such as a hosted copy."""
from __future__ import annotations

import os
import shutil
import subprocess  # nosec B404 - fixed commands from this repository, no user input
import sys
from pathlib import Path

from analyst.config import DB_PATH, ROOT, WAREHOUSE_PATH


def ensure_data(serving: Path = DB_PATH, warehouse: Path = WAREHOUSE_PATH) -> bool:
    """Run the same three steps as `make data` if the serving database is missing. True if it built."""
    if Path(serving).exists():
        return False
    from analyst.publish import publish

    env = {**os.environ, "SEQUELAGENT_WAREHOUSE": str(warehouse)}
    dbt = shutil.which("dbt", path=str(Path(sys.executable).parent)) or "dbt"
    subprocess.run([sys.executable, "-m", "analyst.seed"], cwd=ROOT, env=env, check=True)  # nosec B603
    subprocess.run([dbt, "build", "--profiles-dir", "."], cwd=ROOT / "dbt", env=env, check=True)  # nosec B603
    partial = Path(serving).with_suffix(".partial")
    publish(warehouse, partial)
    partial.replace(serving)          # a build that stops halfway must not look finished
    return True
