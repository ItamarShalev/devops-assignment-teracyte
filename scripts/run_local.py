"""Sequential baseline runner; Argo orchestration is an optional extension."""

import argparse
import getpass
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

from scripts.generate_mock_data import generate_data


ROOT = Path(__file__).resolve().parents[1]


def file_sha256(path: Path) -> str:
    """Return the SHA-256 of a file."""
    with path.open("rb") as opened:
        return hashlib.file_digest(opened, "sha256").hexdigest()


def login_name() -> str:
    """Return the login name, or the user id when the user has no name (some containers)."""
    try:
        return getpass.getuser()
    except (KeyError, OSError):
        return str(os.getuid())


def output_is_valid(
    inference: Path, inputs: Path, experiment_id: str, image_id: str,
    image_sha256: str, model_sha256: str,
) -> bool:
    """A saved output may be used again only for the same experiment, image and model.

    "inference" is the output file of the inference step. "inputs" is the record that this
    runner writes next to it, with the digest of the image the output was made from.
    """
    try:
        output: dict = json.loads(inference.read_text())
        recorded: dict = json.loads(inputs.read_text())
    except (OSError, json.JSONDecodeError):
        # Missing, or cut in the middle by a kill: compute it again.
        return False
    if not isinstance(output, dict) or not isinstance(recorded, dict):
        # Valid JSON that is not a record, such as "null": not a result either.
        return False
    return (
        output.get("experiment_id") == experiment_id
        and output.get("image_id") == image_id
        and output.get("model_sha256") == model_sha256
        and recorded.get("image_sha256") == image_sha256
    )


def models_in_outputs(work_dir: Path, image_ids: list[str]) -> set[str]:
    """Return every model digest that the saved inference outputs of these images name."""
    return {
        json.loads((work_dir / image_id / "inference.json").read_text()).get("model_sha256", "")
        for image_id in image_ids
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the starter pipeline locally")
    parser.add_argument("--experiment-id", default="demo-local")
    # Lets a published model be chosen from outside, without editing the generated manifest.
    parser.add_argument("--model", help='a published version such as v1, or "production"')
    parser.add_argument("--model-path", help="default: the model named in data/manifest.json")
    # For a retry after an interruption. Without it every image is computed again.
    parser.add_argument(
        "--resume", action="store_true",
        help="keep an inference output whose experiment, image and model did not change",
    )
    # People share the databases and the storage. An experiment id belongs to who used it first.
    parser.add_argument(
        "--owner",
        help="who runs this experiment (default: the login name); "
        "another owner cannot run the same id",
    )
    args = parser.parse_args()
    owner: str = args.owner or login_name()
    data_dir = ROOT / "data"
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.exists():
        generate_data(data_dir)
    manifest = json.loads(manifest_path.read_text())
    model_path: str = args.model_path or manifest["model_path"]
    if args.model:
        # Imported here so that a run without --model needs nothing new.
        from scripts.select_model import select_model

        try:
            selected_path, recorded_sha256 = select_model(args.model)
        except (OSError, KeyError, ValueError) as error:
            sys.exit(f"cannot select model {args.model}: {error}")
        if not selected_path.is_file():
            sys.exit(f"model {args.model} is not in the model store: download it first")
        # Checked before any image is processed: the file is the one that Git records.
        with selected_path.open("rb") as model_file:
            actual_sha256: str = hashlib.file_digest(model_file, "sha256").hexdigest()
        if actual_sha256 != recorded_sha256:
            sys.exit(
                f"model {args.model}: digest mismatch: Git says {recorded_sha256}, "
                f"the file is {actual_sha256}"
            )
        model_path = str(selected_path)
    mongo_url = os.getenv("MONGO_URL", "mongodb://localhost:27018")
    with MongoClient(mongo_url) as mongo:
        try:
            mongo["experiments"]["experiments"].update_one(
                # Matches only an experiment of this owner, or one that has no owner yet.
                {"_id": args.experiment_id, "owner": {"$in": [owner, None]}},
                {"$set": {
                    "image_ids": manifest["image_ids"], "status": "PENDING",
                    "created_at": datetime.now(timezone.utc), "owner": owner,
                 },
                 "$unset": {"completed_at": "", "result_count": ""}},
                upsert=True,
            )
        except DuplicateKeyError:
            # The id exists and belongs to somebody else: the database refused to create it
            # again. This is one operation, so two people at the same moment cannot both win.
            existing: dict = mongo["experiments"]["experiments"].find_one(
                {"_id": args.experiment_id}, {"owner": 1}
            ) or {}
            sys.exit(
                f"experiment {args.experiment_id} belongs to {existing.get('owner')}, and this "
                f"run is by {owner}: choose another experiment id"
            )
    work_dir = data_dir / "work" / args.experiment_id
    # Hashed once, and only for a resume: it is compared with the digest in each saved output.
    model_sha256: str = file_sha256(ROOT / model_path) if args.resume else ""
    for image_id in manifest["image_ids"]:
        image_path = data_dir / "objects" / "raw" / f"{image_id}.png"
        image_work = work_dir / image_id
        preprocess = image_work / "preprocess.json"
        inference: Path = image_work / "inference.json"
        inputs: Path = image_work / "inputs.json"
        image_sha256: str = file_sha256(image_path)
        if args.resume and output_is_valid(
            inference, inputs, args.experiment_id, image_id, image_sha256, model_sha256
        ):
            print(json.dumps({"image_id": image_id, "reused": True}))
            continue
        # The record describes the output next to it, so it goes before the output is replaced.
        inputs.unlink(missing_ok=True)
        subprocess.run([
            sys.executable, "-m", "pipelines.steps.preprocess.run", "--experiment-id", args.experiment_id,
            "--image-id", image_id, "--image-path", str(image_path),
            "--mask-path", str(data_dir / "objects" / "masks" / args.experiment_id / f"{image_id}.png"),
            "--output", str(preprocess),
        ], cwd=ROOT, check=True)
        subprocess.run([
            sys.executable, "-m", "pipelines.steps.ml_infer.run", "--experiment-id", args.experiment_id,
            "--image-id", image_id, "--image-path", str(image_path),
            "--preprocess", str(preprocess), "--model-path", model_path,
            "--output", str(inference),
        ], cwd=ROOT, check=True)
        # Written only after the inference finished: a killed run leaves no record,
        # and its image is computed again.
        inputs.write_text(json.dumps({"image_sha256": image_sha256}) + "\n")
    # One experiment is one model. If the model file was replaced while the images were
    # processed, the outputs name two digests, and nothing is written to the databases.
    models: set[str] = models_in_outputs(work_dir, manifest["image_ids"])
    if len(models) != 1:
        sys.exit(
            f"experiment {args.experiment_id}: the outputs name {len(models)} models, not one: "
            "the model changed during the run, so run it again"
        )
    subprocess.run([
        sys.executable, "-m", "pipelines.steps.db_update.run", "--experiment-id", args.experiment_id,
        "--results-dir", str(work_dir),
    ], cwd=ROOT, check=True)
    print(json.dumps({"experiment_id": args.experiment_id, "image_count": len(manifest["image_ids"]), "status": "COMPLETED"}))


if __name__ == "__main__":
    main()
