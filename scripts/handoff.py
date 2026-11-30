"""Model handoff between Data/ML and Dev: publish a model, check it, select it for production.

A model goes through four states, and where its files are says which one it is in:
  run         trained, not checked yet       the store only, under _runs/<run>
  candidate   passed the checks, fit for use  models/candidates/<version>.json
  release     selected for production         models/releases/<version>.json
  production  the release that runs now       models/production.env names it

Runs in the train image. The model store is a folder; MODEL_STORE says where it is.
"""

import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
from abc import ABC, abstractmethod
from argparse import ArgumentParser, Namespace
from pathlib import Path

# Where published models live: a volume here, object storage in the cloud.
STORE: Path = Path(os.getenv("MODEL_STORE", "/model-store"))
# Where "make train" writes: one folder per training run.
RUNS: Path = STORE / "_runs"
# The two files that the supplied training code writes.
FILES: tuple[str, str] = ("model.json", "evaluation.json")
# The version files that are kept in Git. A version has one file, in one of the two folders.
CANDIDATES: Path = Path("models/candidates")
RELEASES: Path = Path("models/releases")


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
        """Add the flags of this command. Every command takes a version and a score limit."""
        # Every argument is a named flag, so a command line reads without knowing the order.
        parser.add_argument("--version", required=True, help="the version name, like v1")
        parser.add_argument(
            "--max-mse", type=float, default=0.001, help="the highest test MSE that is accepted"
        )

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
        # MODEL=production means "the release in the pointer file", so no version may have it.
        if name == "production":
            raise HandoffError('"production" names the pointer file: use another name')

    @staticmethod
    def check_score(name: str, value: object) -> None:
        """A score or a limit must be a real number. NaN would pass every comparison."""
        # bool is a kind of int in Python, so it is refused by name.
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise HandoffError(f"{name} must be a finite number, zero or more: got {value!r}")

    @staticmethod
    def sha256_of_file(path: Path) -> str:
        """Return the SHA-256 of a file, read in chunks so a large model does not fill memory."""
        digest = hashlib.sha256()
        with path.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def find_version(version: str) -> Path:
        """Return the file of a version: it is a candidate or a release, never both."""
        for folder in (RELEASES, CANDIDATES):
            path: Path = folder / f"{version}.json"
            if path.is_file():
                return path
        raise HandoffError(f"version {version} is not a candidate or a release: publish it first")

    @staticmethod
    def stage_version(source: Path, version: str) -> Path:
        """Copy the files of a version to a waiting folder in the store, and return that folder.

        A copy that stops in the middle leaves nothing behind: no version and no waiting folder.
        A name that starts with "_" can never be a version, so nothing reads it by mistake.
        Every call gets its own folder, so two calls at the same time cannot mix their files.
        """
        try:
            STORE.mkdir(parents=True, exist_ok=True)
            waiting: Path = Path(tempfile.mkdtemp(prefix=f"_incoming-{version}-", dir=STORE))
        except OSError as error:
            raise HandoffError(f"cannot write to the store: {error}") from error
        try:
            # mkdtemp makes the folder private. A version must be readable like the others.
            waiting.chmod(0o755)
            for name in FILES:
                shutil.copy2(source / name, waiting / name)
        except OSError as error:
            shutil.rmtree(waiting, ignore_errors=True)
            raise HandoffError(f"cannot copy {version} into the store: {error}") from error
        return waiting

    @staticmethod
    def accept_version(waiting: Path, version: str, sha256: str) -> None:
        """Give the waiting folder the name of the version, unless a good copy is already there."""
        target: Path = STORE / version
        installed: Path = target / "model.json"
        try:
            # A version never changes, so a copy with the right digest is left exactly as it is.
            if installed.is_file() and Command.sha256_of_file(installed) == sha256:
                shutil.rmtree(waiting, ignore_errors=True)
                return
            # What is here now is broken or half-written, so nothing good can be lost.
            shutil.rmtree(target, ignore_errors=True)
            waiting.rename(target)
        except OSError as error:
            raise HandoffError(f"cannot put {version} into the store: {error}") from error

    @staticmethod
    def check_model(artifact: Path, test_mse: float, max_mse: float) -> None:
        """The checks that make a model fit for use. Raise HandoffError at the first that fails."""
        Command.check_score("the test MSE", test_mse)
        Command.check_score("the limit", max_mse)
        # Cheap, so done every time: the supplied loader accepts the file,
        # and it predicts in the agreed shape.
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
        # Expensive in real life, so trusted: the score that was recorded when the model was
        # trained, and that people reviewed in Git with the version file.
        if test_mse > max_mse:
            raise HandoffError(f"test MSE {test_mse} is above the limit {max_mse}")

    @abstractmethod
    def short_help(self) -> str:
        """One line, shown in the list of commands."""

    @abstractmethod
    def help(self) -> str:
        """The full explanation, shown by "<command> --help"."""


class Publish(Command):
    """Turn a training run into a candidate, if it passes the checks."""

    def add_arguments(self, parser: ArgumentParser) -> None:
        super().add_arguments(parser)
        parser.add_argument("--run", required=True, help="the training run to publish")

    def run(self, args: Namespace) -> dict:
        return self.publish(args.version, args.run, args.max_mse)

    def publish(self, version: str, run: str, max_mse: float) -> dict:
        """Check the model of one run, copy it to its version folder and return the metadata."""
        self.check_name(version)
        self.check_name(run)
        if (RELEASES / f"{version}.json").is_file():
            raise HandoffError(f"version {version} is already a release: use a new version")
        source: Path = RUNS / run
        for name in FILES:
            if not (source / name).is_file():
                raise HandoffError(f"{name} is missing in {source}: run the training first")
        try:
            evaluation: dict = json.loads((source / "evaluation.json").read_text())
            test_mse: float = evaluation["test_mse"]
        except (ValueError, KeyError, TypeError) as error:
            raise HandoffError(f"{source}/evaluation.json is not valid: {error!r}") from error

        # A model that fails the checks never becomes a candidate.
        self.check_model(source / "model.json", test_mse, max_mse)

        target: Path = STORE / version
        source_sha256: str = self.sha256_of_file(source / "model.json")
        if target.exists():
            # A version never changes. The same bytes again are fine; other bytes are refused.
            if self.sha256_of_file(target / "model.json") != source_sha256:
                raise HandoffError(
                    f"version {version} already holds another model: use a new version"
                )
        else:
            self.accept_version(self.stage_version(source, version), version, source_sha256)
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
            "evaluation": evaluation,
        }

    def short_help(self) -> str:
        return "turn a training run into a candidate version, if it passes the checks"

    def help(self) -> str:
        return (
            "Check the model of one training run: the supplied loader accepts it, it predicts in "
            "the agreed shape and its recorded score is within the limit. Only then copy it to a "
            "folder named after the version and print the handoff metadata as JSON. A version "
            "never changes: the same model again is fine, another model under the same version "
            "is refused. Publishing does not select the model for production."
        )


class Gate(Command):
    """Check that the file in the store is still the version that was published."""

    def run(self, args: Namespace) -> dict:
        return self.gate(args.version, args.max_mse)

    def gate(self, version: str, max_mse: float, downloaded: Path | None = None) -> dict:
        """Check the digest, then the model itself. Raise HandoffError at the first failure.

        The file that is checked is the one in the store, or a downloaded file that is not
        in the store yet.
        """
        self.check_name(version)
        version_file: Path = self.find_version(version)
        try:
            metadata: dict = json.loads(version_file.read_text())
            recorded_sha256: str = metadata["sha256"]
            test_mse: float = metadata["evaluation"]["test_mse"]
            stored: Path = STORE / metadata["artifact"]
            artifact: Path = downloaded or stored
        except (ValueError, KeyError, TypeError) as error:
            raise HandoffError(f"{version_file} is not a valid version file: {error!r}") from error
        if not artifact.is_file():
            raise HandoffError(f"{artifact} does not exist")

        # Cheap, so computed again: the file is the one that was published.
        actual_sha256: str = self.sha256_of_file(artifact)
        if actual_sha256 != recorded_sha256:
            raise HandoffError(
                f"digest mismatch: the metadata says {recorded_sha256}, "
                f"the file is {actual_sha256}"
            )
        self.check_model(artifact, test_mse, max_mse)
        return {
            "version": version,
            "gate": "passed",
            "artifact": metadata["artifact"],
            "sha256": actual_sha256,
            "test_mse": test_mse,
            "max_mse": max_mse,
        }

    def short_help(self) -> str:
        return "check that a candidate or a release in the store is still what was published"

    def help(self) -> str:
        return (
            "Check that the file in the store has the digest recorded in Git, then repeat the "
            "checks of publishing. Use it before a promotion, and after a model was copied or "
            "downloaded. Cheap checks are computed again; the score is the one recorded in Git "
            "when the version was published, and it is trusted."
        )


class Install(Gate):
    """Put a downloaded version into the store, but only after it passed the gate."""

    def add_arguments(self, parser: ArgumentParser) -> None:
        super().add_arguments(parser)
        parser.add_argument(
            "--source", required=True, type=Path, help="the folder with the downloaded files"
        )

    def run(self, args: Namespace) -> dict:
        source: Path = args.source
        for name in FILES:
            if not (source / name).is_file():
                raise HandoffError(f"{name} is missing in {source}")
        self.check_name(args.version)
        # The gate runs on our own copy, so the file that is checked is the file that is kept.
        waiting: Path = self.stage_version(source, args.version)
        try:
            checked: dict = self.gate(
                args.version, args.max_mse, downloaded=waiting / "model.json"
            )
            # The analysis reads the path in the version file, so the model must land there.
            if checked["artifact"] != f"{args.version}/model.json":
                raise HandoffError(f"unexpected artifact path: {checked['artifact']}")
        except HandoffError:
            # A file that fails changes nothing in the store.
            shutil.rmtree(waiting, ignore_errors=True)
            raise
        self.accept_version(waiting, args.version, checked["sha256"])
        return checked | {"installed": True}

    def short_help(self) -> str:
        return "put a downloaded version into the store, after it passed the gate"

    def help(self) -> str:
        return (
            "Run the gate on a downloaded model file. Only if it passes, copy the files into the "
            "store under the version name. A download that fails the gate leaves the store as "
            "it was, so a version that is already there stays usable."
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
            "A version that fails the gate is never selected. The Makefile then moves the "
            "version file from candidates to releases."
        )


def main() -> None:
    parser = ArgumentParser(description=__doc__.split("\n\n")[0])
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
