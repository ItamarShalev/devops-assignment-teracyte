"""Show that an interrupted analysis can be retried safely, at two failure boundaries.

Boundary A: the database step is killed between its PostgreSQL commit and the MongoDB update.
Boundary B: the analysis is killed in the middle, when the third image starts its inference.

For each boundary the demo records the failure, the state it left, the retry and the final
verification. The retries use the tools as they are: the database step alone, and the runner
with --resume, which keeps a saved inference output only when the experiment, the image and
the model did not change. Exit code 0 means that every step behaved as described.
"""

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from pymongo import MongoClient

from scripts.run_local import file_sha256, output_is_valid
from tests.e2e_verify import EXPECTED_IMAGE_IDS, ROOT, check, check_mongo, check_postgres

DATA_DIR: Path = ROOT / "data"
# The folder with the "sitecustomize" module that kills a process at a chosen place.
INJECT_DIR: Path = ROOT / "tests" / "inject"
POSTGRES_URL: str = os.getenv(
    "POSTGRES_URL", "postgresql://starter:starter@localhost:15432/experiments"
)
MONGO_URL: str = os.getenv("MONGO_URL", "mongodb://localhost:27018")


def run(
    command: list[str], failure: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Run one command from the repository root.

    "failure" holds the variable that tells tests/inject where to kill a process. The
    steps of the pipeline are child processes, and they inherit it.
    """
    environment: dict[str, str] = dict(os.environ)
    if failure:
        environment.update(failure)
        environment["PYTHONPATH"] = str(INJECT_DIR)
    # The output of the steps is captured: this demo prints its own lines.
    return subprocess.run(
        command, cwd=ROOT, env=environment, capture_output=True, text=True, check=False
    )


def run_analysis(
    experiment_id: str, failure: dict[str, str] | None = None, resume: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run the whole analysis with the sequential runner."""
    command: list[str] = [
        sys.executable, "-m", "scripts.run_local", "--experiment-id", experiment_id
    ]
    if resume:
        command.append("--resume")
    return run(command, failure)


def run_database_step(experiment_id: str) -> subprocess.CompletedProcess[str]:
    """Run only the step that writes the results to the two databases."""
    return run([
        sys.executable, "-m", "pipelines.steps.db_update.run",
        "--experiment-id", experiment_id,
        "--results-dir", str(DATA_DIR / "work" / experiment_id),
    ])


def valid_outputs(experiment_id: str, model_sha256: str) -> list[str]:
    """Return the images whose saved output the runner would keep on a resume."""
    valid: list[str] = []
    for image_id in EXPECTED_IMAGE_IDS:
        image_work: Path = DATA_DIR / "work" / experiment_id / image_id
        image_sha256: str = file_sha256(DATA_DIR / "objects" / "raw" / f"{image_id}.png")
        if output_is_valid(
            image_work / "inference.json", image_work / "inputs.json",
            experiment_id, image_id, image_sha256, model_sha256,
        ):
            valid.append(image_id)
    return valid


def reused_images(runner_output: str) -> list[str]:
    """Return the images that the runner reported as reused, from its JSON lines."""
    reused: list[str] = []
    for line in runner_output.splitlines():
        try:
            entry: dict = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict) and entry.get("reused"):
            reused.append(entry["image_id"])
    return reused


def row_counts(experiment_id: str) -> tuple[int, int]:
    """Return the number of rows and the number of different images of one experiment."""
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


def verified(experiment_id: str, model_sha256: str) -> bool:
    """The final verification: no duplicate rows, and the checks of the experiment verifier."""
    rows, images = row_counts(experiment_id)
    no_duplicates: bool = check("no duplicate rows", (rows, images) == (5, 5), f"{rows} rows")
    return all(
        [no_duplicates, check_postgres(experiment_id, model_sha256), check_mongo(experiment_id)]
    )


def boundary_a(stamp: str, model_sha256: str) -> list[bool]:
    """Kill the database step between its PostgreSQL commit and the MongoDB update."""
    experiment_id: str = f"recovery-a-{stamp}"
    results: list[bool] = []
    print(f"\n=== Boundary A: killed between PostgreSQL and MongoDB ({experiment_id}) ===")

    print("\nA1. The failure")
    exit_code: int = run_analysis(experiment_id, {"KILL_BEFORE_COMPLETION": "1"}).returncode
    results.append(check("the run failed", exit_code != 0, f"exit code {exit_code}"))

    print("\nA2. The state it left")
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
    valid: list[str] = valid_outputs(experiment_id, model_sha256)
    results.append(
        check("all saved outputs are valid", valid == EXPECTED_IMAGE_IDS, f"{len(valid)} of 5")
    )

    print("\nA3. The retry: only the database step, with the five saved outputs")
    started: float = time.monotonic()
    exit_code = run_database_step(experiment_id).returncode
    seconds: float = time.monotonic() - started
    results.append(check("the retry passed", exit_code == 0, f"{seconds:.1f} seconds"))

    print("\nA4. The final verification")
    results.append(verified(experiment_id, model_sha256))

    print("\nA5. The plain retry: the whole analysis again, every image computed again")
    started = time.monotonic()
    exit_code = run_analysis(experiment_id).returncode
    seconds = time.monotonic() - started
    results.append(check("the full run passed", exit_code == 0, f"{seconds:.1f} seconds"))
    results.append(verified(experiment_id, model_sha256))
    return results


def boundary_b(stamp: str, model_sha256: str) -> list[bool]:
    """Kill the analysis in the middle, when the third image starts its inference."""
    experiment_id: str = f"recovery-b-{stamp}"
    results: list[bool] = []
    print(f"\n=== Boundary B: killed in the middle of the analysis ({experiment_id}) ===")

    print("\nB1. The failure")
    exit_code: int = run_analysis(experiment_id, {"KILL_AT_IMAGE": "image-003"}).returncode
    results.append(check("the run failed", exit_code != 0, f"exit code {exit_code}"))

    print("\nB2. The state it left")
    rows, _ = row_counts(experiment_id)
    state: dict = mongo_state(experiment_id)
    results.append(check("PostgreSQL has no rows", rows == 0, f"{rows} rows"))
    results.append(check("MongoDB is PENDING", state["status"] == "PENDING", f"{state}"))
    valid: list[str] = valid_outputs(experiment_id, model_sha256)
    results.append(
        check("two outputs are complete", valid == ["image-001", "image-002"], f"{valid}")
    )

    print("\nB3. The database step alone must refuse: results are missing")
    exit_code = run_database_step(experiment_id).returncode
    rows, _ = row_counts(experiment_id)
    state = mongo_state(experiment_id)
    results.append(check("the step failed", exit_code != 0, f"exit code {exit_code}"))
    results.append(
        check(
            "nothing was written",
            rows == 0 and state["status"] == "PENDING",
            f"{rows} rows, status {state['status']}",
        )
    )

    print("\nB4. The retry: the runner with --resume")
    started: float = time.monotonic()
    completed: subprocess.CompletedProcess[str] = run_analysis(experiment_id, resume=True)
    seconds: float = time.monotonic() - started
    results.append(
        check("the retry passed", completed.returncode == 0, f"{seconds:.1f} seconds")
    )
    reused: list[str] = reused_images(completed.stdout)
    results.append(
        check("it kept the two valid outputs", reused == ["image-001", "image-002"], f"{reused}")
    )

    print("\nB5. The final verification")
    results.append(verified(experiment_id, model_sha256))
    return results


def main() -> int:
    stamp: str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    manifest: dict = json.loads((DATA_DIR / "manifest.json").read_text())
    model_sha256: str = file_sha256(ROOT / manifest["model_path"])
    results: list[bool] = boundary_a(stamp, model_sha256) + boundary_b(stamp, model_sha256)
    print(f"\n{'PASS' if all(results) else 'FAIL'}  all {len(results)} steps")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
