"""Find a published model by name: a version such as v1, or "production".

Used by the runner and by the verifier, so both choose a model in the same way.
"""

import json
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[1]
# Where published models are mounted in the analysis container.
STORE: Path = Path("/model-store")
# A version has one file: under releases if it was selected for production, else under candidates.
VERSION_FOLDERS: tuple[Path, Path] = (ROOT / "models" / "releases", ROOT / "models" / "candidates")
# The file that names the release production uses now.
POINTER: Path = ROOT / "models" / "production.env"


def select_model(name: str) -> tuple[Path, str]:
    """Return the path of a model and the digest recorded for it in Git."""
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
