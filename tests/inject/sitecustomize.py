"""A controlled failure for tests/recovery_demo.py. It changes no code of the pipeline.

Python imports a module named "sitecustomize" at startup when it finds one on its path. The
demo puts this folder on PYTHONPATH and sets KILL_BEFORE_COMPLETION=1, only for the run that
must fail. The process is then killed at the moment it tries to mark an experiment as
COMPLETED in MongoDB: after the PostgreSQL rows were committed, and before the status changed.
That is the gap between the two databases, hit at the same place on every run.
"""

import os
import signal
from typing import Any

if os.getenv("KILL_BEFORE_COMPLETION") == "1":
    from pymongo.collection import Collection
    from pymongo.results import UpdateResult

    original_update_one = Collection.update_one

    def update_one(self: Collection, filter: Any, update: Any, *args: Any, **kwargs: Any) -> UpdateResult:
        """Kill this process, like a stopped container, instead of writing COMPLETED."""
        if update.get("$set", {}).get("status") == "COMPLETED":
            # SIGKILL cannot be caught: no cleanup code runs, as with a node that disappears.
            os.kill(os.getpid(), signal.SIGKILL)
        return original_update_one(self, filter, update, *args, **kwargs)

    Collection.update_one = update_one  # type: ignore[method-assign]
