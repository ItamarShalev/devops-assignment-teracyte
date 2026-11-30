"""Model handoff between Data/ML and Dev: publish a model, check it, select it for production.

Runs in the train image. The model store is a folder; MODEL_STORE says where it is.
"""

import hashlib
import json
import os
import re
import shutil
import sys
from abc import ABC, abstractmethod
from argparse import ArgumentParser, Namespace
from pathlib import Path

# Where published models live: a volume here, object storage in the cloud.
STORE: Path = Path(os.getenv("MODEL_STORE", "/model-store"))
# Where "make train" writes: one folder per training run.
RUNS: Path = STORE / "_runs"
# The two files that the supplied training code writes.
FILES: tuple[str, str] = ("model.json", "evaluation.json")
# The candidate files that are kept in Git, one per published version.
CANDIDATES: Path = Path(os.getenv("MODEL_CANDIDATES", "models/candidates"))


class HandoffError(Exception):
    """A handoff step failed. The message says why."""


class Command(ABC):
    """One handoff command. A subclass gives its flags, what it does and its help texts.

    Every class keeps the same order: flags, run, helpers, short help, help.
    """

    # Every subclass adds itself here when it is defined.
    registry: list[type["Command"]] = []

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        Command.registry.append(cls)

    @property
    def name(self) -> str:
        """The command name: the class name in snake_case, so PromoteModel is promote_model."""
        return re.sub(r"(?<!^)(?=[A-Z])", "_", type(self).__name__).lower()

    def add_arguments(self, parser: ArgumentParser) -> None:
        """Add the flags of this command. Every command takes a version."""
        # Every argument is a named flag, so a command line reads without knowing the order.
        parser.add_argument("--version", required=True, help="the release name, like v1")

    @abstractmethod
    def run(self, args: Namespace) -> dict:
        """Do the work and return the result. Print nothing; raise HandoffError on failure."""

    def render(self, result: dict) -> str:
        """Turn the result into the text that main prints. JSON, unless a command says otherwise."""
        return json.dumps(result, indent=2)

    @staticmethod
    def check_name(name: str) -> None:
        """A version or a run becomes a folder name, so only simple names are allowed."""
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
            raise HandoffError(f"invalid name: {name}")

    @staticmethod
    def sha256_of_file(path: Path) -> str:
        """Return the SHA-256 of a file, read in chunks so a large model does not fill memory."""
        digest = hashlib.sha256()
        with path.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @abstractmethod
    def short_help(self) -> str:
        """One line, shown in the list of commands."""

    @abstractmethod
    def help(self) -> str:
        """The full explanation, shown by "<command> --help"."""


class Publish(Command):
    """Copy the model of one training run to its own version folder."""

    def add_arguments(self, parser: ArgumentParser) -> None:
        super().add_arguments(parser)
        parser.add_argument("--run", required=True, help="the training run to publish")

    def run(self, args: Namespace) -> dict:
        return self.publish(args.version, args.run)

    def publish(self, version: str, run: str) -> dict:
        """Copy the files of one training run to the version folder and return the metadata."""
        self.check_name(version)
        self.check_name(run)
        source: Path = RUNS / run
        for name in FILES:
            if not (source / name).is_file():
                raise HandoffError(f"{name} is missing in {source}: run the training first")
        target: Path = STORE / version
        source_sha256: str = self.sha256_of_file(source / "model.json")
        if target.exists():
            # A version never changes. The same bytes again are fine; other bytes are refused.
            if self.sha256_of_file(target / "model.json") != source_sha256:
                raise HandoffError(
                    f"version {version} already holds another model: use a new version"
                )
        else:
            target.mkdir(parents=True)
            for name in FILES:
                shutil.copy2(source / name, target / name)
        model: dict = json.loads((target / "model.json").read_text())
        return {
            "version": version,
            # The training run this version was published from.
            "run": run,
            # Relative to the store, so moving the store changes only MODEL_STORE.
            "artifact": f"{version}/model.json",
            "sha256": source_sha256,
            "format": model["format"],
            "input": "array of shape (n, 2), columns: " + ", ".join(model["feature_names"]),
            "output": "vector of shape (n,), one prediction per row",
            "evaluation": json.loads((target / "evaluation.json").read_text()),
        }

    def short_help(self) -> str:
        return "publish the model of a training run as a version and print its metadata"

    def help(self) -> str:
        return (
            "Copy model.json and evaluation.json of one training run to a folder named after "
            "the version, and print the handoff metadata as JSON. A version never changes: "
            "publishing the same model again is fine, another model under the same version is "
            "refused. Publishing does not select the model for production."
        )


class Gate(Command):
    """Check a published version before Dev may use it."""

    def add_arguments(self, parser: ArgumentParser) -> None:
        super().add_arguments(parser)
        parser.add_argument(
            "--max-mse", type=float, default=0.001, help="the highest test MSE that is accepted"
        )

    def run(self, args: Namespace) -> dict:
        return self.gate(args.version, args.max_mse)

    def gate(self, version: str, max_mse: float) -> dict:
        """Run the four checks. Raise HandoffError at the first one that fails."""
        self.check_name(version)
        candidate: Path = CANDIDATES / f"{version}.json"
        if not candidate.is_file():
            raise HandoffError(f"no candidate file {candidate}: publish the version first")
        metadata: dict = json.loads(candidate.read_text())
        artifact: Path = STORE / metadata["artifact"]
        if not artifact.is_file():
            raise HandoffError(f"{artifact} is not in the model store")

        # 1. Cheap, so computed again: the file is the one that was published.
        actual_sha256: str = self.sha256_of_file(artifact)
        if actual_sha256 != metadata["sha256"]:
            raise HandoffError(
                f"digest mismatch: the metadata says {metadata['sha256']}, "
                f"the file is {actual_sha256}"
            )

        # 2 and 3. Cheap: the supplied loader accepts the file and it predicts in the agreed shape.
        # Imported here because only the train image holds the training example.
        from examples.model_lifecycle.train import load_model, make_dataset, predict

        try:
            model: dict = load_model(artifact)
            _, _, features, _ = make_dataset()
            predictions = predict(model, features)
        except ValueError as error:
            raise HandoffError(f"the model does not load or predict: {error}") from error
        if predictions.shape != (len(features),):
            raise HandoffError(f"wrong output shape: {predictions.shape}")

        # 4. Expensive in real life, so trusted: the score recorded when the model was trained.
        test_mse: float = metadata["evaluation"]["test_mse"]
        if test_mse > max_mse:
            raise HandoffError(f"test MSE {test_mse} is above the limit {max_mse}")
        return {
            "version": version,
            "gate": "passed",
            "artifact": metadata["artifact"],
            "sha256": actual_sha256,
            "test_mse": test_mse,
            "max_mse": max_mse,
        }

    def short_help(self) -> str:
        return "check a published version before it can be used"

    def help(self) -> str:
        return (
            "Check that the published file is the one in the metadata, that the supplied loader "
            "accepts it, that it predicts in the agreed shape, and that the score recorded at "
            "training time is within the limit. Cheap checks are computed again; the score is "
            "trusted, because the digest proves it is the same file."
        )


class Promote(Gate):
    """Select a version for production, but only after it passed the gate."""

    def run(self, args: Namespace) -> dict:
        # The gate raises HandoffError on any failed check, so nothing below runs for a bad model.
        checked: dict = self.gate(args.version, args.max_mse)
        return {
            "MODEL_VERSION": checked["version"],
            "MODEL_ARTIFACT": checked["artifact"],
            "MODEL_SHA256": checked["sha256"],
        }

    def render(self, result: dict) -> str:
        # The pointer is an env file: make, Compose and Kubernetes read it without any code.
        return "\n".join(f"{key}={value}" for key, value in result.items())

    def short_help(self) -> str:
        return "select a version for production, after it passed the gate"

    def help(self) -> str:
        return (
            "Run the gate on the version. Only if it passes, return the production pointer: "
            "the version, the path of the model in the store and its digest. "
            "A version that fails the gate is never selected."
        )


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    # Every subclass of Command is a command: no list to keep up to date.
    for command in (command_class() for command_class in Command.registry):
        command_parser = subparsers.add_parser(
            command.name, help=command.short_help(), description=command.help()
        )
        command.add_arguments(command_parser)
        # Remember which object handles this command.
        command_parser.set_defaults(handler=command)
    args = parser.parse_args()

    # Only this function prints and exits. The commands return a result or raise an error,
    # so another command or other code can call them.
    try:
        result: dict = args.handler.run(args)
    except HandoffError as error:
        sys.exit(str(error))
    # The result goes to standard output; the Makefile saves it into the repository.
    print(args.handler.render(result))


if __name__ == "__main__":
    main()
