"""Controlled failures for tests/recovery_demo.py. It changes no code of the pipeline.

Python imports a module named "sitecustomize" at startup when it finds one on its path. The
demo puts this folder on PYTHONPATH only for the run that must fail, and chooses the place
of the failure with one of two variables. Each place is the same on every run.

KILL_BEFORE_COMPLETION=1
    Kill the process at the moment it tries to mark an experiment as COMPLETED in MongoDB:
    after the PostgreSQL rows were committed, and before the status changed.

KILL_AT_IMAGE=<image id>
    Kill the inference step of that image as it starts, in the middle of the analysis.
"""

import os
import signal
import sys
from typing import Any


def kill_this_process() -> None:
    """Stop like a container that was removed: SIGKILL cannot be caught, no cleanup runs."""
    os.kill(os.getpid(), signal.SIGKILL)


# The full command line of this process. Each step of the pipeline is its own process.
command_line: list[str] = sys.orig_argv
image_to_kill: str | None = os.getenv("KILL_AT_IMAGE")

if image_to_kill and "pipelines.steps.ml_infer.run" in command_line and image_to_kill in command_line:
    kill_this_process()

if os.getenv("KILL_BEFORE_COMPLETION") == "1":
    from pymongo.collection import Collection
    from pymongo.results import UpdateResult

    original_update_one = Collection.update_one

    def update_one(self: Collection, filter: Any, update: Any, *args: Any, **kwargs: Any) -> UpdateResult:
        """Kill this process instead of writing COMPLETED."""
        if update.get("$set", {}).get("status") == "COMPLETED":
            kill_this_process()
        return original_update_one(self, filter, update, *args, **kwargs)

    Collection.update_one = update_one  # type: ignore[method-assign]
