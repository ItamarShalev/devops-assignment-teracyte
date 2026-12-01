"""Show that an interrupted analysis can be retried safely.

The steps:
1. Run the analysis and kill it at the gap between the two databases.
2. Show the state it left: rows in PostgreSQL, and MongoDB still PENDING.
3. Decide which inference outputs can be used again: same experiment, same image, same model.
4. Retry only the database step with those outputs, and verify the result.
5. Run the whole analysis again, and verify that no row was added twice.

Exit code 0 means that every step behaved as described.
"""

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from pymongo import MongoClient

from tests.e2e_verify import EXPECTED_IMAGE_IDS, ROOT, check, check_mongo, check_postgres

DATA_DIR: Path = ROOT / "data"
# The folder with the "sitecustomize" module that kills the process at the gap.
INJECT_DIR: Path = ROOT / "tests" / "inject"
POSTGRES_URL: str = os.getenv(
    "POSTGRES_URL", "postgresql://starter:starter@localhost:15432/experiments"
)
MONGO_URL: str = os.getenv("MONGO_URL", "mongodb://localhost:27018")


def run_analysis(experiment_id: str, kill_before_completion: bool) -> int:
    """Run the sequential runner and return its exit code."""
    environment: dict[str, str] = dict(os.environ)
    if kill_before_completion:
        environment["KILL_BEFORE_COMPLETION"] = "1"
        # The runner starts each step as a new Python process. They inherit these two values.
        environment["PYTHONPATH"] = str(INJECT_DIR)
    command: list[str] = [
        sys.executable, "-m", "scripts.run_local", "--experiment-id", experiment_id
    ]
    # The JSON lines of the steps are hidden: this demo prints its own lines.
    completed: subprocess.CompletedProcess[bytes] = subprocess.run(
        command, cwd=ROOT, env=environment, capture_output=True, check=False
    )
    return completed.returncode


def row_counts(experiment_id: str) -> tuple[int, int]:
    """Return the number of rows and the number of different images for one experiment."""
    with psycopg.connect(POSTGRES_URL) as connection:
        row: tuple[int, int] | None = connection.execute(
            "SELECT count(*), count(DISTINCT image_id) FROM image_metrics"
            " WHERE experiment_id = %s",
            (experiment_id,),
        ).fetchone()
    return row if row else (0, 0)


def mongo_state(experiment_id: str) -> dict:
    """Return the status fields of the experiment document."""
    with MongoClient(MONGO_URL) as mongo:
        document: dict | None = mongo["experiments"]["experiments"].find_one(
            {"_id": experiment_id}
        )
    document = document or {}
    return {
        "status": document.get("status"),
        "result_count": document.get("result_count"),
        "completed_at": document.get("completed_at"),
    }


def sha256_of_file(path: Path) -> str:
    """Return the SHA-256 of a file."""
    with path.open("rb") as opened:
        return hashlib.file_digest(opened, "sha256").hexdigest()


def reusable_outputs(experiment_id: str, model_sha256: str) -> list[str]:
    """Return the images whose saved inference output may be used again.

    An output is valid only for the experiment, the image and the model that made it. The
    file records all three, so a changed model makes every old output invalid.
    """
    reusable: list[str] = []
    for image_id in EXPECTED_IMAGE_IDS:
        path: Path = DATA_DIR / "work" / experiment_id / image_id / "inference.json"
        if not path.is_file():
            continue
        try:
            output: dict = json.loads(path.read_text())
        except json.JSONDecodeError:
            # A half-written file from a killed step is not a result.
            continue
        if (
            output.get("experiment_id") == experiment_id
            and output.get("image_id") == image_id
            and output.get("model_sha256") == model_sha256
        ):
            reusable.append(image_id)
    return reusable


def retry_database_step(experiment_id: str) -> int:
    """Run only the step that failed, with the outputs that are already on disk."""
    command: list[str] = [
        sys.executable, "-m", "pipelines.steps.db_update.run",
        "--experiment-id", experiment_id,
        "--results-dir", str(DATA_DIR / "work" / experiment_id),
    ]
    return subprocess.run(command, cwd=ROOT, capture_output=True, check=False).returncode


def main() -> int:
    experiment_id: str = f"recovery-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}"
    manifest: dict = json.loads((DATA_DIR / "manifest.json").read_text())
    model_sha256: str = sha256_of_file(ROOT / manifest["model_path"])
    results: list[bool] = []
    print(f"experiment: {experiment_id}")

    print("\n1. Run the analysis and kill it before MongoDB is marked COMPLETED")
    exit_code: int = run_analysis(experiment_id, kill_before_completion=True)
    results.append(check("the run failed", exit_code != 0, f"exit code {exit_code}"))

    print("\n2. The state the failure left")
    rows, images = row_counts(experiment_id)
    state: dict = mongo_state(experiment_id)
    results.append(check("PostgreSQL has the rows", (rows, images) == (5, 5), f"{rows} rows"))
    results.append(
        check(
            "MongoDB does not claim completion",
            state == {"status": "PENDING", "result_count": None, "completed_at": None},
            f"found {state}",
        )
    )

    print("\n3. Which saved inference outputs may be used again")
    same_model: list[str] = reusable_outputs(experiment_id, model_sha256)
    other_model: list[str] = reusable_outputs(experiment_id, "0" * 64)
    results.append(
        check("same model", same_model == EXPECTED_IMAGE_IDS, f"{len(same_model)} of 5 valid")
    )
    results.append(
        check("another model", other_model == [], f"{len(other_model)} of 5 valid")
    )

    print("\n4. Retry only the database step, with the saved outputs")
    started: float = time.monotonic()
    exit_code = retry_database_step(experiment_id)
    seconds: float = time.monotonic() - started
    results.append(check("the retry passed", exit_code == 0, f"{seconds:.1f} seconds"))
    rows, images = row_counts(experiment_id)
    results.append(check("no duplicate rows", (rows, images) == (5, 5), f"{rows} rows"))
    results.append(check_postgres(experiment_id, model_sha256))
    results.append(check_mongo(experiment_id))

    print("\n5. Run the whole analysis again on the same experiment")
    started = time.monotonic()
    exit_code = run_analysis(experiment_id, kill_before_completion=False)
    seconds = time.monotonic() - started
    results.append(check("the full run passed", exit_code == 0, f"{seconds:.1f} seconds"))
    rows, images = row_counts(experiment_id)
    results.append(check("still no duplicate rows", (rows, images) == (5, 5), f"{rows} rows"))
    results.append(check_postgres(experiment_id, model_sha256))
    results.append(check_mongo(experiment_id))

    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
