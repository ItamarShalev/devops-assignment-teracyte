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

## Stage 3: model handoff between Data/ML and Dev

### The workflow, from a notebook to the analysis

A solid arrow happens by itself. A dashed arrow means a person decides.

```mermaid
flowchart TD
    notebook["Notebook<br>try ideas on a small sample"]
    code["Training code in Git<br>pull request, checked by CI"]
    job["Training job in the train container<br>in the cloud: GPU machines, checkpoints (design)"]
    runs["Runs side by side<br>each with its evaluation"]
    candidate["Candidate<br>passed the checks"]
    release["Release<br>selected in a reviewed pull request"]
    analysis["Dev's analysis step<br>reads the release, records its digest"]

    notebook --> code
    code -.->|a person starts it| job
    job --> runs
    runs -.->|a person picks one| candidate
    candidate -.->|a person promotes it| release
    release --> analysis
```

| Topic | In the cloud (design, not built) | In this repository (built and run) |
|---|---|---|
| Training environment | the `train` image, run as a job on the cluster | the same image, run by Compose |
| CPU and GPU | notebooks and checks on CPU; training on a GPU pool that scales to zero | CPU only |
| Dataset access | read-only, through the identity of the training job | synthetic data, made by the code |
| Credentials | an identity per job with one role; no keys in code or in Git | a `gh` login to download; CI uses its own short-lived token, with write access only in the `train` and `release` jobs |
| Artifact persistence | object storage: runs, then versions | a Docker volume, and GitHub Releases |
| Job cleanup | the job is deleted when it ends; old runs expire by a storage rule | `--rm` on every run |

### A model has four states, and its file says which one

- **Decision:** A model is in one of four states, and the place of its file says which:

  | State | Meaning | Where |
  |---|---|---|
  | run | trained, not checked yet | only in the model store, under `_runs/<run>`. Not in Git |
  | candidate | passed the checks, fit for use | `models/candidates/<version>.json` |
  | release | was selected for production | `models/releases/<version>.json` |
  | production | the release in use now | `models/production.env` names it |

  On promotion the file moves from `candidates` to `releases`, so a version has exactly one file.
- **Why:** At first every published model was a "release". That mixed a model we only tried,
  a model that is fit for use, and a model that production really used. Now `make publish`
  runs the checks, so a model that fails never becomes a candidate.
- **Alternative:** One folder and a `status` field inside each file.
- **Trade-off:** Two folders to look in.
- **Later:** In production the runs go to the shared store too, so people can pass a model to
  each other and try it. The states also say what is safe to delete: runs expire by
  themselves, an unused candidate can be removed, a release is kept for rollback.
  And because the releases are a clear list, a nightly or weekly job can run longer quality
  checks on every one of them.

### The gate: cheap things are computed again, expensive things are trusted

- **Decision:** Before a model is used, the gate computes the digest of the file again, loads
  it with the supplied loader and checks the shape of its predictions. It does not compute
  the score again: it reads the score that was recorded at training time.
- **Why:** The first three checks take less than a second, also for a big model. An evaluation
  on a real model takes minutes or hours on a GPU, so it runs once, in the training job.
  The gate does not protect against an attacker. It catches honest mistakes: a file that was copied
  wrongly, or a score that belongs to an earlier run.
- **Alternative:** Compute the score again in the gate. For the toy model that costs almost
  nothing, so it would be free here, but it would not show how a real model is handled.
- **Trade-off:** The digest covers the model file only. If someone edits the recorded score by
  hand, the gate does not see it; the pull request review has to.

### Promotion and rollback

- **Decision:** `make promote VERSION=v1` runs the gate. Only if it passes, it writes
  `models/production.env` and moves the version file to `releases`. A person commits the two
  changes and opens a pull request. Rollback is the same command with an earlier release.
- **Why:** The task says publication must not select a model for production by itself.
  Here publishing and promoting are two commands, and the pull request is the approval.
  The history of the pointer file in Git shows every version production used, and when.
- **Alternative:** Keep the pointer inside the model store, next to the models.
- **Trade-off:** Git can name a model that a machine does not have. That machine downloads it
  first with `make download`, and the gate checks it. A missing model stops the run; the
  analysis never falls back to another model in silence.

### A shared model store, and moving to another provider

- **Decision:** Models are shared through GitHub Releases, under names such as `model-v1`.
  A candidate is a pre-release there and a release is a full release.
  CI does the writing: the `train` job uploads a candidate and the `release` job marks the
  production release. People only read, with `make download`, which runs the gate on the file.
- **This is for the exercise only.** GitHub Releases stands in for the object storage of a
  cloud. On a move to a cloud, the `fetch` target and two CI steps change. The flow stays
  the same, so nothing here depends on one cloud.
- **Why:** A model that exists on one machine cannot be checked on another. A CI runner starts
  with an empty store, so without a shared place CI could only check a model it trained itself.
  A release has a name, which is our version, and it does not expire. The artifacts of a
  workflow run belong to one run and are deleted after some time.
- **Alternative:** Object storage in the cloud. That is the production answer; it needs an
  account, and a reviewer could not run it.
- **Trade-off:** An upload that stops in the middle starts again from zero. That is fine for a
  small file. A model of 1.5 GiB needs storage that uploads in parts.
  `make download` needs `gh`, the GitHub CLI, on the machine. When it is missing or not logged
  in, the command says so and explains how to get the files by hand.
- **Who can change a published model?** The repository has release immutability on, so the
  files of a release cannot be replaced, added or deleted after it is published (tested).
  `model-v1` is the exception: it was published before the setting. The upload has no
  `make` target. Limit: a person with write access can still create or delete a whole
  release by hand; in production only the identity of CI writes to the storage. A wrong
  file is still caught: the gate checks the digest before a promotion and on every download,
  before the file enters the store, and the analysis checks it again before it runs.
- **Is this a vendor-only registry?** No. The training, the handoff tool and the analysis only
  read and write files in a folder. The whole flow runs on one machine without GitHub.
  `gh` is called in one Makefile target and in two CI steps, and nowhere else.

**What changes on a move to another provider**

| | Changes | Stays the same |
|---|---|---|
| Storage | the `fetch` target and the two CI steps that upload and mark; the store location; the Terraform code of the storage stage | the version files and the pointer in Git, the gate, the digest check |
| Training | who starts the container (Compose here, a job on the cluster there); the GPU machines; the identity that reads the data | the `train` image and its command, the handoff tool |

It stays small for three reasons: the version files keep a path relative to the store,
the model is plain JSON, and the code talks to a folder and not to a service.

### Who owns what, and which workflow checks it

- **Decision:** Every path has one owner, and the owner's workflow checks a change to it.
  A path that both teams depend on starts both workflows.

  | Kind of change | Paths | `ci-core-dev` | `ci-data-ml` |
  |---|---|---|---|
  | Application | `services/**` | runs | - |
  | Analysis | `pipelines/**`, `scripts/run_local.py`, `scripts/select_model.py` | runs | - |
  | Training | `examples/model_lifecycle/**` | - | runs |
  | Model-only publication | `models/candidates/**` | - | runs |
  | Promotion | `models/releases/**`, `models/production.env` | runs | runs |
  | Shared | `Dockerfile`, `.dockerignore`, `compose.yaml`, `Makefile`, `requirements.lock`, `scripts/handoff.py`, `tests/test_model_lifecycle.py` | runs | runs |
  | Terraform storage (next stage, not built yet) | `infra/**` | will run | - |

  This table is read from the `paths` lists of the two workflow files. Each workflow also
  runs when its own file changes, and `requirements-local.txt` starts only `ci-core-dev`.
- **Why:** A new candidate must not rebuild the API, and an API change must not train a model.
  A promotion changes what Dev runs, so Dev's checks run on it too.
- **Alternative:** One workflow that looks at the changed files and skips jobs.
- **Trade-off:** The lists are written by hand. A new shared file must be added to both.
  `ci-core-dev` lists `scripts/**` and `tests/**` whole, so a change to the Data/ML test file
  also starts Dev's workflow. That costs minutes and skips nothing.

**Shared scripts, dependencies and configuration**

| Item | Class | Who changes it |
|---|---|---|
| `scripts/run_local.py`, `scripts/generate_mock_data.py` | shared script, on Dev's path | Dev, with DevOps |
| `scripts/select_model.py` | shared script: how the analysis finds a model | DevOps |
| `scripts/handoff.py` | the handoff contract between the teams | DevOps, reviewed by both |
| `requirements-local.txt` | dependencies, the input | the team that needs the package |
| `requirements.lock` | dependencies, generated by `make lock` | nobody by hand |
| `Dockerfile`, `compose.yaml`, `Makefile` | shared configuration | DevOps |
| `models/candidates`, `models/releases` | version files | Data/ML |
| `models/production.env` | configuration: what production uses | changed only by a promotion |

`models/production.env` is not a secret. It holds a version name, a path and a digest.

### Settings are flags, not environment variables

- **Decision:** A person chooses a model with a flag: `make analysis MODEL=v1` becomes
  `--model v1`. Environment variables are kept for addresses of services only.
- **Why:** A flag is visible in the command and in the log of the run. An environment variable
  that was set an hour ago in the same shell changes the result without a sign.
- **Alternative:** `MODEL_PATH` in the environment, which was my first plan.
- **Trade-off:** One small change in `scripts/run_local.py`, which is shared code: two flags.

### A fix in Dev's code goes through Dev

- **Decision:** The runner used a selected model without comparing it to the digest in Git.
  I fixed it, but in its own pull request with one change, which asks Dev to review it.
- **Why:** The risk is real: results could be stored for a model that nobody reviewed.
  But `scripts/run_local.py` runs Dev's analysis, and Dev has to know what changed in it.
- **Alternative:** Fix it inside the handoff pull request, or leave it and only report it.
- **Trade-off:** One more pull request, and the fix waits for another team.

### CI trains in a simple way

- **Decision:** The `train` job of `ci-data-ml` runs the training itself and waits for it.
  It starts only from a button, with a run name and a version name.
- **Why:** The toy model trains in seconds, so waiting is the simplest thing that is correct.
  Each pull request that touches Data/ML paths still runs a short training as a smoke
  test, to prove the code runs.
- **Alternative:** The real form, which is design only here. The job sends the training to
  GPU machines and ends. When the training ends, an event starts a second job that downloads
  the model, checks it and opens a pull request with the candidate file.
- **Trade-off:** With training that takes hours, a job that waits would hit the time limit of
  the runner and pay for an idle machine.
- **Also considered:** A separate workflow file for training. It would get its own line in the
  Actions list. I kept one file, so that training and publication are in the Data/ML workflow,
  where a reader looks for them. A training run is found by its name, `train <run> as
  <version>`, or with the filter `event:workflow_dispatch`.

### Not done in this stage

- Training that runs apart from CI, as described above. Design only.
- `make publish` does not look in the shared store. If a version name is used there and not
  in this checkout, the upload in CI fails, after the training already ran.
- `model-v1` was published before release immutability was turned on, so it is not locked.
  `model-v2`, the release in production now, is locked.
- Nothing stops a person with write access from creating a release by hand. A tag rule for
  `model-*` is not possible here: in a personal repository GitHub does not let the CI
  identity pass such a rule. The `main` branch is protected: a change enters only through
  a pull request.
- Required status checks on `main`. Both workflows start by path, and a required check that
  does not start would block the pull request. It needs one job that always runs.
- A lock for two downloads of the same version at the same moment into one store.
  The worst case is a missing version, never a wrong model.
- No experiment tracker. Runs are compared by their `evaluation.json` files.
- The service images are not pushed to a registry.

### An issue I met and how I checked the fix

- **What happened:** The first `models/releases/v1.json` was not valid JSON. It started with
  the Docker build log.
- **Why:** `make publish` saved the standard output of one command that both built the image
  and ran the tool. The build wrote its log to the same output.
- **How I found it:** The gate refused the version, because it could not read the file.
- **The fix:** The image is built by a separate target, `build-ml`, before the tool runs.
  The output of the tool is the only thing that is saved.
- **How I checked:** I published again, the file started with `{`, and `make gate` passed.
  The Makefile now has a comment on that line that explains it.
