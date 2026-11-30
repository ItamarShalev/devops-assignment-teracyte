"""Sequential baseline runner; Argo orchestration is an optional extension."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from pymongo import MongoClient

from scripts.generate_mock_data import generate_data


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the starter pipeline locally")
    parser.add_argument("--experiment-id", default="demo-local")
    # Lets a published model be chosen from outside, without editing the generated manifest.
    parser.add_argument("--model", help='a published version such as v1, or "production"')
    parser.add_argument("--model-path", help="default: the model named in data/manifest.json")
    args = parser.parse_args()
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
        mongo["experiments"]["experiments"].update_one(
            {"_id": args.experiment_id},
            {"$set": {"image_ids": manifest["image_ids"], "status": "PENDING", "created_at": datetime.now(timezone.utc)},
             "$unset": {"completed_at": "", "result_count": ""}},
            upsert=True,
        )
    work_dir = data_dir / "work" / args.experiment_id
    for image_id in manifest["image_ids"]:
        image_path = data_dir / "objects" / "raw" / f"{image_id}.png"
        image_work = work_dir / image_id
        preprocess = image_work / "preprocess.json"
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
            "--output", str(image_work / "inference.json"),
        ], cwd=ROOT, check=True)
    subprocess.run([
        sys.executable, "-m", "pipelines.steps.db_update.run", "--experiment-id", args.experiment_id,
        "--results-dir", str(work_dir),
    ], cwd=ROOT, check=True)
    print(json.dumps({"experiment_id": args.experiment_id, "image_count": len(manifest["image_ids"]), "status": "COMPLETED"}))


if __name__ == "__main__":
    main()
