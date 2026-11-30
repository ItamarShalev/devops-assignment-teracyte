"""Run one analysis and verify its results in PostgreSQL and MongoDB.

Exit codes:
0 - all checks passed
1 - a check failed
2 - the analysis failed, a database could not be read, or the verifier stopped with an error
3 - timeout.
"""

import argparse
import hashlib
import json
import os
import secrets
import signal
import subprocess
import sys
import time
import traceback
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from pymongo import MongoClient
from pymongo.errors import PyMongoError

# The repository root: this file is in tests/, one level below it.
ROOT: Path = Path(__file__).resolve().parents[1]
# The five images the starter generates. The check wants exactly these.
EXPECTED_IMAGE_IDS: list[str] = [f"image-{number:03d}" for number in range(1, 6)]
# Where published models are mounted, and the files in Git that describe them.
STORE: Path = Path("/model-store")
# A version has one file: under releases if it was selected for production, else under candidates.
VERSION_FOLDERS: tuple[Path, Path] = (ROOT / "models" / "releases", ROOT / "models" / "candidates")
POINTER: Path = ROOT / "models" / "production.env"


def sha256_of_file(path: Path) -> str:
    """Return the SHA-256 of a file, read in chunks so a large model does not fill memory."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def select_model(name: str) -> tuple[Path, str]:
    """Return the path and the expected digest of a version. "production" reads the pointer."""
    if name == "production":
        pointer: dict[str, str] = dict(
            line.split("=", 1) for line in POINTER.read_text().splitlines() if line
        )
        return STORE / pointer["MODEL_ARTIFACT"], pointer["MODEL_SHA256"]
    for folder in VERSION_FOLDERS:
        version_file: Path = folder / f"{name}.json"
        if version_file.is_file():
            metadata: dict = json.loads(version_file.read_text())
            return STORE / metadata["artifact"], metadata["sha256"]
    raise FileNotFoundError(f"{name} is not a candidate or a release")


def run_analysis(
    experiment_id: str, model_path: Path, timeout_seconds: float
) -> tuple[int | None, float]:
    """Run the analysis. Return its exit code (None on timeout) and the elapsed seconds."""
    command: list[str] = [
        sys.executable, "-m", "scripts.run_local",
        "--experiment-id", experiment_id,
        "--model-path", str(model_path),
    ]
    # A monotonic clock never jumps when the system time is changed.
    start: float = time.monotonic()
    # A new session gives the runner its own process group, so the steps it starts
    # can be stopped together with it.
    process = subprocess.Popen(command, cwd=ROOT, start_new_session=True)
    try:
        exit_code: int | None = process.wait(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        # Stop the runner and every step it started.
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        exit_code = None
    return exit_code, time.monotonic() - start


def check(name: str, passed: bool, detail: str) -> bool:
    """Print one line for a check and return its result."""
    print(f"{'PASS' if passed else 'FAIL'}  {name}: {detail}")
    return passed


def check_postgres(experiment_id: str, expected_sha256: str) -> bool:
    """Exactly the five expected images, the expected model digest, and metric values in range."""
    postgres_url: str = os.getenv(
        "POSTGRES_URL", "postgresql://starter:starter@localhost:15432/experiments"
    )
    with psycopg.connect(postgres_url) as connection:
        rows: list[tuple[str, str, float, float]] = connection.execute(
            "SELECT image_id, model_sha256, foreground_fraction, mean_intensity"
            " FROM image_metrics WHERE experiment_id = %s ORDER BY image_id",
            (experiment_id,),
        ).fetchall()
    image_ids: list[str] = [row[0] for row in rows]
    digests: set[str] = {row[1] for row in rows}
    ids_ok: bool = check("PostgreSQL rows", image_ids == EXPECTED_IMAGE_IDS, f"found {image_ids}")
    digest_ok: bool = check(
        "model digest",
        digests == {expected_sha256},
        f"expected {expected_sha256}, found {sorted(digests)}",
    )
    # A fraction is between 0 and 1, and an 8-bit pixel intensity between 0 and 255.
    metrics_ok: bool = check(
        "metric values",
        bool(rows) and all(0.0 <= row[2] <= 1.0 and 0.0 <= row[3] <= 255.0 for row in rows),
        "foreground_fraction in 0..1, mean_intensity in 0..255",
    )
    return ids_ok and digest_ok and metrics_ok


def check_mongo(experiment_id: str) -> bool:
    """The experiment is marked COMPLETED and counts five results."""
    mongo_url: str = os.getenv("MONGO_URL", "mongodb://localhost:27018")
    with MongoClient(mongo_url) as mongo:
        document: dict | None = mongo["experiments"]["experiments"].find_one(
            {"_id": experiment_id}
        )
    # A missing document must fail the checks, not crash the script.
    status: str | None = document.get("status") if document else None
    count: int | None = document.get("result_count") if document else None
    status_ok: bool = check("MongoDB status", status == "COMPLETED", f"found {status}")
    count_ok: bool = check(
        "MongoDB result_count", count == len(EXPECTED_IMAGE_IDS), f"found {count}"
    )
    return status_ok and count_ok


def read_database(
    name: str, check_function: Callable[..., bool], *arguments: str
) -> bool | None:
    """Run the checks of one database. Return None when the database cannot be read."""
    try:
        return check_function(*arguments)
    except (psycopg.Error, PyMongoError) as error:
        print(f"FAIL  {name}: cannot read the database: {error}")
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--timeout", type=float, default=180.0, help="seconds allowed for the analysis"
    )
    parser.add_argument("--expected-sha256", help="default: computed from the model file")
    parser.add_argument(
        "--model", help='a version such as v1, or "production"; default: the fixture model'
    )
    args = parser.parse_args()

    manifest_path: Path = ROOT / "data" / "manifest.json"
    if not manifest_path.exists():
        print("FAIL  fixtures: data/manifest.json is missing, run the fixtures first")
        return 2

    # 1. The model and its expected digest, before anything runs.
    if args.model:
        # A release: the digest is the value recorded in Git when the release was published.
        try:
            model_path, expected_sha256 = select_model(args.model)
        except (OSError, KeyError, ValueError) as error:
            print(f"FAIL  model: cannot select {args.model}: {error!r}")
            return 2
    else:
        # The fixture: the digest is computed from the file itself.
        manifest: dict = json.loads(manifest_path.read_text())
        model_path = ROOT / manifest["model_path"]
        expected_sha256 = sha256_of_file(model_path) if model_path.is_file() else ""
    if not model_path.is_file():
        # Never fall back to another model in silence.
        print(f"FAIL  model: {model_path} does not exist")
        return 2
    if args.expected_sha256 is not None:
        expected_sha256 = args.expected_sha256

    # 2. A new experiment id, so results of an earlier run cannot pass the checks.
    stamp: str = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    experiment_id: str = f"verify-{stamp}-{secrets.token_hex(2)}"
    print(f"experiment: {experiment_id}")
    print(f"model: {model_path}")
    print(f"expected model digest: {expected_sha256}")

    # 3. The analysis, timed.
    exit_code, seconds = run_analysis(experiment_id, model_path, args.timeout)
    if exit_code is None:
        print(f"FAIL  timeout: stopped after {seconds:.1f} s, the limit is {args.timeout:.0f} s")
        return 3
    if exit_code != 0:
        print(f"FAIL  analysis: exit code {exit_code} after {seconds:.1f} s")
        return 2
    check("analysis time", True, f"{seconds:.1f} s, the limit is {args.timeout:.0f} s")

    # 4. The results in both databases. Both are always checked, also when one cannot be read.
    postgres_ok: bool | None = read_database(
        "PostgreSQL", check_postgres, experiment_id, expected_sha256
    )
    mongo_ok: bool | None = read_database("MongoDB", check_mongo, experiment_id)
    if postgres_ok is None or mongo_ok is None:
        # Not a wrong result: the results could not be checked at all.
        return 2
    return 0 if postgres_ok and mongo_ok else 1


def run() -> int:
    """Run main. A crash must not look like a failed check, which is exit code 1."""
    try:
        return main()
    except Exception:
        traceback.print_exc()
        print("FAIL  verifier: stopped by an error, see the traceback above")
        return 2


if __name__ == "__main__":
    sys.exit(run())
