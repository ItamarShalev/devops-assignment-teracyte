# Architecture and decisions

One short paragraph per major choice: the decision, why, one alternative and the trade-off.
The document grows with the stages. Evidence for every claim is in [EVIDENCE.md](EVIDENCE.md).

## Stage 1: the workloads in containers

### One Dockerfile, two targets

- **Decision:** One Dockerfile with a shared base and two targets: `runtime` for Dev (API, worker,
  analysis) and `train` for Data/ML (training only).
- **Why:** The runner starts the three analysis steps as processes in one container, and they pass
  files to each other by a local path. So they need one Python environment, and one image is the
  simple way to give them that. One base also gives both teams the same locked library versions.
- **Alternative:** A separate image for each service and each analysis step.
- **Trade-off:** Both targets share the base, so the `train` image also carries the API and database
  libraries, and a change in the lock rebuilds it too. Both images are 342 MB (measured on my
  machine, see EVIDENCE.md): Python itself is about 200 MB and the libraries 129 MB.
- **Later:** In the cloud, an orchestrator can run each step as its own container, with a small image
  and files passed through object storage. On one machine that is more images to keep in sync for
  little gain.
- **Also:** The image runs as a normal user `app` (uid 10001), not as root, because nothing in it
  needs root. The two data folders belong to that user, so a new Docker volume is writable.
- **Also:** The images install from `requirements.lock`, one exact version per library, written by
  `make lock` from Dev's requirement files. The Dev workflow fails if the lock is out of date. The lock has no
  hashes, and nothing updates the versions automatically.
- **Why uv:** It installs faster than `pip`, it reads the same requirement files, and it also
  writes the lock file, so one tool does both jobs. Later it can manage the versions in development
  too, with one lock for the laptop and the image.
- **Also:** uv is used only while building and is not in the final images. Taking it out cut the
  runtime image from 405 MB to 342 MB.

### One Makefile for all the commands

- **Decision:** The commands are `make` targets: `make up`, `make analysis`, `make smoke`.
  A developer and the CI run the same targets.
- **Why:** The real commands are long, and without one place for them they end up copied in the
  README and the CI file, and the copies stop matching. With a target I fix a command once, and when
  the CI fails I can run the same target on my machine.
- **It wraps, it does not replace:** Each target runs normal `docker`, `docker compose` or `curl`
  commands. The direct commands still work without `make`. The file is a short, uniform list of the
  project's commands in one place.
- **Alternative:** A shell script, or plain commands in the README.
- **Trade-off:** `make` (and `curl` for `smoke`) must be installed, and a target name hides the command
  behind it. Most targets are one command; `smoke` is a few commands with a short wait loop.
  `make -n <target>` prints the commands of any target, ready to run directly.

### Data lives in a Docker volume

- **Decision:** The API, the worker and the analysis share one Docker volume, `data`, mounted at
  `/app/data`. The test images and the mock model are generated inside a container, not on the host.
- **Why:** The starter saves full paths inside its data files. In Stage 0 these were paths of my
  machine, so data made on the host cannot be used in a container as it is. Making the data inside
  a container fixes that. A new volume also belongs to the non-root user of the image; a host folder
  would not.
- **Alternative:** Mount the `./data` folder of the host into the containers.
- **Trade-off:** The files are not in the project folder. To look at them I go through a container,
  for example `docker compose exec worker ls data/objects/reports`. `make down` keeps the volume but
  the databases have no named volume, so the files stay and the database rows are gone. Deleting the files
  needs `docker compose --profile jobs down --volumes`.

### Services start only when their dependencies are healthy

- **Decision:** The API and the worker have health checks, and every `depends_on` waits for
  `service_healthy`. `make up` returns only when all services are healthy. The analysis is a one-shot
  job behind a Compose profile: `up` skips it, and `make analysis` runs it once and fails with a
  nonzero exit code if the job fails.
- **Why:** A started container is not a ready one. PostgreSQL needs a moment before it accepts
  connections, and an analysis that starts before that fails too early.
- **Alternative:** A fixed `sleep` before the analysis.
- **Trade-off:** `make up` waits until every check passes. The API check only calls `/openapi.json`,
  so it shows that the API answers, not that it can reach the databases. A real health endpoint
  belongs in Dev's code, which I did not change.

### Resource limits come from measurements

- **Decision:** The API, the worker and the analysis have CPU and memory limits. The worker runs
  two processes instead of the Celery default of one per CPU core.
- **Why:** I measured the peak memory of each container (`memory.peak`) and set the limit above it.
  With the Celery default, the worker's memory depends on the machine: 1 GB when idle on a 24-core
  host. With two worker processes it is about 210 MiB and no longer depends on the number of cores.
  In three single runs with 1, 2 and 4 CPUs the analysis was not faster, so one is enough.
  Each limit is at least twice the measured peak. The margin is large because I tested only
  five images and no real load. With real traffic I would measure again and tighten it.
- **Alternative:** No limits, or round numbers without a measurement.
- **Trade-off:** Measured with the five test images. Real load can need more. The databases have
  no limits: in the cloud they are managed services, so local numbers would not carry over, and a
  database that is killed by a low limit can lose data.
- **Later:** If the workloads move to Kubernetes, these numbers can help choose the requests and
  limits of the pods.

### CI from the start

- **Decision:** The two workflows were added in the second pull request, together with the image and
  before the Compose stage. They started with only a build and the unit tests, and each stage adds
  its own steps.
- **Why:** I wanted a standard from the beginning, not checks that arrive at the end. From then on,
  every code change to `main` builds and passes the tests on a clean machine. So a problem shows up
  in the pull request that caused it.
- **Alternative:** Build everything first and add CI as the last step.
- **Trade-off:** Each pull request waits for the run: about 20 seconds at first, about 80 seconds now.
  Docs-only changes skip CI because of the path filters. GitHub does not enforce the rule here: a
  private repository on the free plan has no branch protection, so I kept it myself: I merged only
  after green CI. In a team I would make the checks required.
  The workflows install nothing: Docker, Compose and `make` come with the GitHub runner image
  `ubuntu-24.04`. A self-hosted runner would need them installed first.
- **Also:** Actions are pinned by commit hash and the two base images by digest, because a tag can be
  moved to other content. Dependabot is configured to update them, but has not opened a pull request
  here yet. The database images in `compose.yaml` are still tags only.

### Not done in this stage

- **The limits are not tested under load.** They come from five test images and a few requests,
  and the databases have no limits.
- **Both images also contain tests.** That is how `make test` runs them inside the images.
  A production image would not ship them.
- **No cold build time on my machine.** The build in EVIDENCE.md used the local Docker cache. On a
  clean GitHub runner, building the runtime image and running the unit tests took 15 seconds.

### An issue I met and how I checked the fix

- **The issue:** In Stage 0 a report file existed after the Celery export, but nothing showed that this
  export wrote it. My first draft of `make smoke`, before I committed it, had the same problem: it
  waited three seconds and checked that the file exists. A report from an earlier run would pass,
  even if the worker did nothing.
- **The fix:** `make smoke` now deletes the report before it queues the export, waits for the file for
  up to 30 seconds, and fails if it does not appear.
- **How I checked it:** Both ways, in EVIDENCE.md. In the normal run, the task id that the API returned
  is the same id that the worker log reports as succeeded, with the path of the file it wrote. Then I
  told the worker to stop taking tasks and ran `make smoke` again: the export was queued, no report
  appeared, and the target failed.
- **Limit:** The check shows that a new report was written, not which task wrote it. A stricter
  check would ask Celery for the result of that task id.

## Stage 2: verify an experiment

### A plain script with its own exit codes

- **Decision:** The verifier is a plain Python script. It exits with 1 for a wrong result, 3 on
  timeout, and 2 when the check could not be done: the fixtures are missing, the analysis
  fails, the results cannot be read, or the verifier itself crashes.
- **Why:** Each failure needs a different action, so one code for all would hide which one happened.
- **Alternative:** A pytest test: nicer reports, but every failed test gives the same exit code, 1.
- **Not done:** Runs leave their rows and files behind. The metric check tests only the range.
