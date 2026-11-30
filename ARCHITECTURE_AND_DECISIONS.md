# Architecture and decisions

One short paragraph per major choice: the decision, why, one alternative and the trade-off.
The document grows with the stages. Evidence for every claim is in [EVIDENCE.md](EVIDENCE.md).

## Stage 1: the workloads in containers

### One Dockerfile with two targets

- **Decision:** one `Dockerfile`. A shared `base` stage installs the libraries; the target `runtime` is
  Dev's image (API, worker, analysis) and the target `train` is Data/ML's image (training only).
- **Why:** the task accepts one shared image with different commands. Two targets on one base keep the
  libraries identical for both teams, and the Data/ML workflow builds `train` without the API code.
- **Alternative:** one Dockerfile per service or per analysis step.
- **Trade-off:** the image holds the libraries of every step, so it is larger than any single service
  needs (about 405 MB), and a change in one step's requirements rebuilds the base for all.

### The containers run as a non-root user

- **Decision:** the image creates the user `app` (uid 10001) and runs as it. `/app/data` and
  `/model-store` belong to that user.
- **Why:** nothing in the workloads needs root, and a process that is broken into then has fewer rights.
- **Alternative:** the default, root.
- **Trade-off:** a mounted volume must be writable by that user. The image owns the two mount points, so
  a new named volume gets the right owner; a folder mounted from the host would need its owner set by hand.

### uv installs the libraries, from Dev's own requirement files

- **Decision:** the image installs `requirements-local.txt` with `uv pip install`. The requirement files
  are not changed.
- **Why:** the task says to use `requirements-local.txt`. Installing is the slow part of the build and uv
  is a faster installer that reads the same files, so Dev can keep using `pip` on a laptop.
- **Alternative:** `pip` in the image too.
- **Trade-off:** one more tool to know, and until the versions are locked (Stage 3) `pip` on a laptop and
  uv in the image may choose different versions inside the allowed ranges.

### A Makefile is the single place for commands

- **Decision:** every command is a `make` target. People and both CI workflows run the same targets.
- **Why:** the commands are long and were about to be copied into the README, the evidence and CI. The
  assignment asks CI to reuse local commands; with one target there is only one copy to keep right.
- **Alternative:** a shell script, or the raw commands written out in the README.
- **Trade-off:** `make` must be installed, and a target hides the command behind a name. To limit that,
  each target is one or two plain commands, `make` prints them as it runs, and `make -n <target>` prints
  them without running.

### The analysis is a one-shot service behind a Compose profile

- **Decision:** the `analysis` service has `profiles: ["jobs"]`. `docker compose up` skips it;
  `docker compose run --rm analysis` starts it, and its exit code is the runner's exit code.
- **Why:** the API and the worker run all the time, the analysis runs once and ends. A service that ends
  does not belong in `up --wait`, which waits for services to be running or healthy.
- **Alternative:** a normal service that starts with every `up`.
- **Trade-off:** one more idea to explain, and `down` needs `--profile jobs` to also clean up the job.

### Generated data lives in a named volume

- **Decision:** the API, the worker and the analysis share the named volume `data` at `/app/data`.
  The fixtures are generated inside a container.
- **Why:** data and model weights must stay outside the image layers. The starter stores absolute paths
  in its files, so data generated on the host does not work in a container (seen in Stage 0); generating
  it where it is used removes the problem. A named volume also gets the right owner for the non-root user.
- **Alternative:** mount the host folder `./data` into the containers.
- **Trade-off:** the files are not visible in the project folder. They are read through a container, for
  example `docker compose exec worker ls data/objects/reports`.

### Services wait for healthy dependencies

- **Decision:** the API and the worker have their own health checks, and every `depends_on` uses
  `condition: service_healthy`. `make up` uses `--wait`.
- **Why:** the task asks that dependencies are ready before the analysis starts. "Started" is not
  "ready": PostgreSQL accepts connections a moment after its container starts.
- **Alternative:** plain `depends_on`, or a fixed `sleep` before the analysis.
- **Trade-off:** startup takes a few seconds longer, and the API check uses `/openapi.json`, a page
  FastAPI serves by itself. It shows that the API answers, not that its databases are reachable. A real
  health endpoint belongs to Dev's code, which this task does not change.

### Addresses come from environment variables with service-name defaults

- **Decision:** Compose passes `POSTGRES_URL`, `MONGO_URL`, `CELERY_BROKER_URL` and
  `CELERY_RESULT_BACKEND`, written as `${VAR:-default}`. The defaults use the service names.
- **Why:** inside a container `localhost` is that container, so the starter's defaults cannot work. With
  defaults in Compose a clean checkout runs with no `.env` file, and another environment overrides them.
- **Alternative:** a committed `.env` file.
- **Trade-off:** the default addresses carry the starter's demo password in `compose.yaml`. That is
  acceptable for a local database only; a real environment supplies its own values from a secret store.

### CI exists from the first pull request and pins what it uses

- **Decision:** both workflows were added before the first feature and grow with each stage. Actions are
  pinned by commit and the two base images by digest; Dependabot is configured to update both.
- **Why:** every pull request is then checked on a clean runner, which finds "works on my machine"
  problems early. A tag can be moved to other content; a commit or a digest cannot.
- **Alternative:** add CI at the end, and use tags such as `v7` and `python:3.14-slim`.
- **Trade-off:** the pinned lines are long, and changing the Python version means changing the tag and
  the digest together. Updates no longer arrive by themselves, only through a pull request. Dependabot is
  configured for this, but it has not opened a pull request in this repository yet, so that part is not shown.

### Not done in this stage

- **Library versions are not locked.** The requirement files give ranges, so two builds on different
  days can install different versions. A lock file is planned for Stage 3, where the model digest depends on it.
- **No resource limits.** The preprocess step builds a Python list with one item per pixel and can use
  much memory. A limit should come from a measurement, and none was taken yet.
- **No optimized image per step.** All workloads share one image. Separate step images need an
  orchestrator, because the runner starts the steps as processes in one environment.
- **No cold build time.** The recorded build used the local Docker cache.

### An issue met in this stage, and how the fix was verified

- **The issue:** in Stage 0 the Celery export looked fine, but the evidence could not prove it: a report
  file existed, and nothing tied it to the task that was just queued. The first version of `make smoke`
  had the same weakness. It waited a fixed three seconds and then checked that the report file existed,
  so a report left by an earlier run would pass the check even if the worker did nothing.
- **The fix:** `make smoke` deletes the report before it queues the export, then polls for the file for
  up to 30 seconds and fails if it never appears.
- **How it was verified:** in the fresh-clone run in EVIDENCE.md the task id returned by the API
  (`d225c751-...`) is the id the worker's log reports as succeeded, with the path of the file it wrote.
  The same target runs in the Dev workflow on every pull request.
