# Architecture and decisions

One short paragraph per major choice: the decision, why, one alternative and the trade-off.
The document grows with the stages. Evidence for every claim is in [EVIDENCE.md](EVIDENCE.md).

**Where each task is.** A stage is one task of the assignment, in the order they were done.

| Task of the assignment | In this file | In EVIDENCE.md | State |
|---|---|---|---|
| Containerize the workloads | Stage 1 | Stage 0 (the starter as received), Stage 1 | built and run |
| Verify an experiment | Stage 2 | Stage 2 | built and run |
| Support notebook-to-model delivery and Dev | Stage 3 | Stage 3 | built and run; training apart from CI is design |
| Plan a cost-conscious cloud deployment | Stage 4, and `docs/cloud-prices.md` | none: design and calculation, nothing was run | design |
| Implement storage with Terraform | Stage 5 | Stage 5 | built; the real deployment is an optional extra |
| Optional: failure recovery | Optional task: failure recovery | the same name | built and run |
| Optional: isolated development environments | Optional task: isolated development | the same name | the owner rule is built and run; the cluster part is design |
| Optional: Argo, training platform, portable storage | - | - | not attempted |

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
- **Trade-off:** Each pull request waits for its run. Docs-only changes skip CI because of the
  path filters. `main` is protected: a change enters only through a pull request. The checks
  are not marked as required, because a workflow that a path filter skips would then block
  the merge for good; I merged only after green CI. In a team, one job that always runs
  would be the required check.
  The workflows install nothing: Docker, Compose and `make` come with the GitHub runner image
  `ubuntu-24.04`. A self-hosted runner would need them installed first.
- **Also:** Actions are pinned by commit hash and the two base images by digest, because a tag can be
  moved to other content. Dependabot proposes their updates. It is told to ignore a new minor or
  major version of Python, because people decide that; a new digest of the same version is still
  proposed. The database images in `compose.yaml` are still tags only.

### Not done in this stage

- **The limits are not tested under load.** They come from five test images and a few requests,
  and the databases have no limits.
- **Both images also contain tests.** That is how `make test` runs them inside the images.
  The runtime image also holds the failure injection of the recovery demo, `tests/inject`,
  which does nothing unless a run asks for it. A production image would ship neither.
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
    job["Training job in the train container<br>in the cloud: GPU machines (design)"]
    runs["Runs side by side<br>each with its evaluation"]
    candidate["Candidate<br>passed the checks"]
    release["Release<br>selected in a reviewed pull request"]
    analysis["Dev's analysis step<br>reads the release, records its digest"]

    notebook -.->|a person moves it to code| code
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

- **The handoff:** One JSON file per version, written by `make publish`. It holds the
  release `version`, the `artifact` location (a path relative to the model store), the
  expected digest `sha256`, what the model takes as `input` and gives as `output`, and the
  `evaluation` results. `models/production.env` holds the version, the path and the digest
  of the release that production uses.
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
- **Later:** The states also say what is safe to delete: runs expire by themselves, an
  unused candidate can be removed, a release is kept for rollback.

### The gate: cheap things are computed again, expensive things are trusted

- **Decision:** Before a model is used, the gate computes the digest of the file again, loads
  it with the supplied loader and checks the shape of its predictions. It does not compute
  the score again: it reads the score that was recorded at training time.
- **Why:** The first three checks take seconds, also for a big model. An evaluation on a
  real model takes minutes or hours on a GPU, so it runs once, in the training job.
  The gate does not protect against an attacker. It catches honest mistakes, such as a file
  that was copied wrongly.
- **Alternative:** Compute the score again in the gate. For the toy model that costs almost
  nothing, so it would be free here, but it would not show how a real model is handled.
- **Trade-off:** The digest covers the model file only. If someone edits the recorded score by
  hand, the gate does not see it; the pull request review has to.

### Promotion and rollback

- **Decision:** `make promote VERSION=v1` runs the gate. Only if it passes, it writes
  `models/production.env` and moves the version file to `releases`. A person commits the two
  changes and opens a pull request. Rollback is the same command with an earlier release.
  The default score limit is 0.001; `MAX_MSE=<n>` changes it for one command.
- **Why:** A new model must not reach production without a person's review. So publishing
  and promoting are two commands, and the pull request is the approval.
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
- **Who can change a published model?** The repository has release immutability on (the
  setting is printed in EVIDENCE, final checks), so the
  files of a published release cannot be replaced, added or deleted. Limit: a person with
  write access can still create or delete a whole release by hand. A wrong file is still
  caught: the gate checks the digest before a promotion and on every download, and
  `make analysis MODEL=...` checks it again before it runs.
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
  | Shared | `Dockerfile`, `.dockerignore`, `compose.yaml`, `Makefile`, `requirements.lock`, `scripts/handoff.py` | runs | runs |
  | Terraform storage | `infra/**` | runs | - |

  This table is read from the `paths` lists of the two workflow files. A third workflow,
  `ci-infra`, only deploys the storage and is described in stage 5. Each workflow also
  runs when its own file changes, and `requirements-local.txt` starts only `ci-core-dev`.
- **Why:** A new candidate must not rebuild the API, and an API change must not train a model.
  A promotion changes what Dev runs, so Dev's checks run on it too.
- **Alternative:** One workflow that looks at the changed files and skips jobs.
- **Trade-off:** The lists are written by hand. A new shared file must be added to both.
  `ci-core-dev` lists `scripts/**` and `tests/**` whole, so a change to the Data/ML test file,
  `tests/test_model_lifecycle.py`, also starts Dev's workflow. That costs minutes and skips
  nothing.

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
- **Trade-off:** A change in `scripts/run_local.py`, which is shared code: two flags.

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
- Nothing stops a person with write access from creating a release by hand. In a personal
  repository GitHub does not let the CI identity pass a tag rule, so there is none.
- No experiment tracker. Runs are compared by their `evaluation.json` files.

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

## Stage 4: a cost-conscious cloud deployment

This stage is design and calculation only. Nothing here was deployed.
The two calculations use the hypothetical rates of the task's worksheet, and no other price.

There is more research behind these choices, and it is kept apart so that nothing is written
twice: [docs/cloud-prices.md](docs/cloud-prices.md). It is the optional extra with real, dated
Azure list prices. It holds:

- the estimated monthly cost of this design, part by part, with a cheaper way for each part,
  what it would save and why it was not taken;
- the comparison of four regions by price and by how often Spot nodes are taken, which is how
  the region was chosen;
- the two calculations below again, at real prices, and the prices behind the managed
  services and the network path.

### What every choice was weighed on

- **Maintenance:** who has to keep it running, and how much work that is.
- **Engineer time:** we are a small company. An engineer's hour is worth more than most of the
  savings below, so a small saving that costs upkeep work is not taken.
- **Price and saving:** what it costs a month, and what the cheaper option really saves.
- **Stability for customers:** what a customer feels when it fails.
- **Speed:** of the work, and of the people who do it.
- **Convenience** for the researchers and the developers.
- **Freedom to move:** only open interfaces, and a written way to move every part.
- **No extra points of failure** that someone has to handle later.

### Where everything runs

Provider: Azure, one region, one Kubernetes cluster. The region is chosen in two steps.
First come the conditions that are not about price: a regulation on where data may be kept,
where the cameras and today's data are, and customers in a certain place for whom the speed
of the API really matters. Among the regions that pass these, price and how often Spot nodes
are taken decide; by those two it would be Sweden Central (the comparison is in the prices
file).

The diagram in Stage 3 shows the path of a model; this table shows where each part of it runs.

| Part | Where it runs | Capacity |
|---|---|---|
| API | the cluster, regular nodes | always on |
| Worker | the cluster, regular nodes | always on |
| Broker (Redis) | managed Redis in production; a plain container in development and CI | always on |
| Production batch analysis | the cluster, Spot nodes; regular nodes as fallback | scales to zero |
| Notebook users | JupyterHub on the cluster, regular nodes; a small GPU as a choice | shut down when idle |
| Training workers | the cluster, Spot GPU nodes, as jobs that run the `train` image | scales to zero |
| PostgreSQL | the provider's managed PostgreSQL | always on |
| MongoDB | MongoDB Atlas, managed by the vendor, in the same region | always on |
| Datasets | object storage: a working area, and a locked area once a production model used them | - |
| Model artifacts | object storage: runs and candidates in the working area, promoted models in the locked area | - |

- **Why one cluster:** All four kinds of work run on one platform, and Kubernetes exists on
  every cloud. That is less to maintain, and little to rewrite on a move.
- **Alternative:** A separate managed service of the provider for each part. Less to operate,
  but a move means a rewrite, and the task rules out Azure ML.

### Reliable capacity, Spot and scale to zero

- **Reliable:** the API, the worker, the broker and the two databases. A customer feels it when
  one of them stops, so they do not run on Spot.
- **Spot, scales to zero:** the batch analysis. A job is short and can run again: the results
  are written with an upsert, so a second run creates no duplicates.
- **Fallback for the analysis:** a second pool of regular nodes, only for the analysis, that
  also starts at zero. Both analysis pools have a taint, and only analysis jobs tolerate it
  and require one of the two pools, so they never run on the API's nodes. The autoscaler is
  set to grow the Spot pool first. Customers' analyses do not wait for a person. *Limits:*
  the autoscaler waits up to 15 minutes for a Spot node before it tries the regular pool, and
  a job that started on a regular node stays there. This is my design; it was not tested.
- **Spot, no fallback:** training. Without a GPU node it waits, and no customer notices.
- **Not on Spot:** notebooks. A person sits in front of them.
- **The cost of Spot:** the price gap is large, but the work must survive an interruption.
  For the analysis that is a retry. For training it is checkpoint code that Data/ML maintains.

### Managed where data or customers are at stake

- **PostgreSQL, managed:** a mistake in a database costs data, so backups and recovery are not
  our upkeep work. It is the real PostgreSQL engine and the code holds only a connection
  string. *Other option:* a pod in the cluster, cheaper, and the backups become our work.
- **MongoDB, Atlas:** the same engine we test with, and it exists on other clouds.
  *Other option:* the provider's MongoDB-compatible service, another engine on one cloud.
- **Redis:** it holds only the queue of export requests. The choice follows who the exports
  serve. If customers ask for them, a lost request is not worth the small saving, so
  production uses managed Redis; development and CI use a plain container.
- **The rule:** managed where data is kept or a customer is affected; a plain container where
  nothing is lost. What this rule costs a month is in the prices file.

### Datasets and model artifacts

- **Two kinds of data.** Images and masks are short-lived and are deleted every day. A model
  that reached production, and the dataset it was trained on, must stay and must not change.
- **Decision:** a working area for runs, candidates and datasets in use, and a locked area
  that receives a model and its dataset when the model is promoted. Locked means a retention
  policy on that one container: files can be added and read, not changed or deleted.
  The promotion step copies the files in. Dev and the analysis only read.
- **Expiry:** runs expire by a rule. A candidate that nobody promoted expires later, and a
  person then removes its file from Git; until then the gate refuses it, because the file is
  gone.
- **Why candidates are not locked:** the digest of each is in Git and the gate checks it
  before a promotion, so the worst case is a retrain, never a wrong model in production.
- The containers and the lock are built in stage 5. The expiry of runs and candidates and the
  read-only access are still design; the table in stage 5 says which is which.

### Calculation 1: the storage policy

Worksheet rates: hot 0.02 and cool 0.01 USD per GiB-month, 1 GiB = 1,024 MiB, 30 days.

| Step | Formula | Result |
|---|---|---|
| Raw images a day | 500,000 x 10 MiB / 1,024 | 4,882.81 GiB |
| Masks a day | 500,000 x 1 MiB / 1,024 | 488.28 GiB |
| Baseline, all hot 30 days | (4,882.81 + 488.28) x 30 | 161,132.81 GiB |
| Baseline cost | 161,132.81 x 0.02 | 3,222.66 USD a month |
| Alternative, hot | 4,882.81 x 7 + 488.28 x 30 | 48,828.13 GiB |
| Alternative, cool | 4,882.81 x 23 | 112,304.69 GiB |
| Alternative, total stored | 48,828.13 + 112,304.69 | 161,132.81 GiB |
| Alternative cost | 48,828.13 x 0.02 + 112,304.69 x 0.01 | 2,099.61 USD a month |
| Difference | 3,222.66 - 2,099.61 | 1,123.05 USD a month |

- **Recommendation:** the alternative policy. It is one setting, with no code to maintain.
- **Trade-off:** An image that is read again after day 7 pays a charge per GiB. So 7 days must
  cover the time in which a repeat analysis is likely.
- **Provider detail:** On Azure the cool tier has a minimum of 30 days and our images stay 23,
  so the 7 missing days are charged: 4,882.81 x 7 x 0.01 = 341.80 USD. At the worksheet
  rates the saving is then 1,123.05 - 341.80 = 781.25 USD a month.

### Calculation 2: analysis compute and model delivery

| Step | Formula | Result |
|---|---|---|
| On-Demand | 100 node-hours x 30 x 0.20 | 600 USD a month |
| Spot, with 20% retries | 100 x 1.2 x 30 x 0.06 | 216 USD a month |
| Difference | 600 - 216 | 384 USD a month |
| Model transfer, no cache | 2,000 x 1.5 GiB | 3,000 GiB a day |
| Model transfer, with cache | 4 x 1.5 GiB | 6 GiB a day |

- **Recommendation:** Spot for the analysis, and a copy of the model on the local disk of each
  node, named by its digest.
- **Startup benefit:** A job on a node that already has the model starts at once. Without the
  cache every job first downloads 1.5 GiB.
- **Cache loss:** When a Spot node is taken its cache is gone, and the new node downloads the
  model once. I read the worksheet's 4 warmups a day as such node changes and scale-ups.
- **Alternative:** A shared volume for the model. No downloads, but every job reads the model
  over the network, and it is one more service to pay for, maintain and move.
- **Where network charges can apply:** between regions, out to the internet, and through any
  device that bills per GiB, such as a private endpoint or a NAT gateway. The storage and the
  cluster are in one region, and the bulk data path avoids such devices. No price is named
  here; the prices file has them.

### Open interfaces

- **Storage:** the code only opens files in a folder; no storage SDK is in it. Data that is
  read once is mounted into the pod as a folder. Data that is read again and again, the model
  and a training dataset, is copied to the local disk first, so that a GPU does not wait.
- **Starting work:** a Kubernetes CronJob looks for experiments that are PENDING in MongoDB
  and starts a job for each. The job is named after the experiment, so Kubernetes refuses
  to start a second one while the first exists. A job has a time limit and a number of
  retries; only after they are used up does it stay failed, for a person to look at.
  The database is the work list. No provider event service is used. *Other option:* a queue.
  It starts faster, but it needs a change in Dev's code and one more part that can fail.
- **Databases and queue:** the standard PostgreSQL, MongoDB and Redis protocols, with the
  address in configuration.
- **Identity:** each job has its own identity with one role. No keys in code or in Git.

### GPUs, idle notebooks and interrupted training

- **Idle notebooks:** shut down after one hour without activity, as the Jupyter server
  reports it: running code and saving files count. The files stay on the researcher's own
  disk; only what was in
  memory is lost. That disk is a working area: code goes to Git, data to a dataset.
- **GPU utilization:** A notebook can have a small GPU, as a choice and not as the default,
  because GPU code fails in ways that do not show on a CPU and a researcher's time costs more
  than the GPU. Large GPUs are only for training jobs, which release the node when they end.
  *Other option:* notebooks without a GPU, cheaper and slower for the people.
- **Interrupted training:** A Spot node is taken with short notice. The job saves a checkpoint
  on a timer, into object storage and not on the node's disk, which is lost with the node. It
  writes the new one to its own folder, then a small "latest" file that names it, and only
  then removes the oldest. A save that is cut in the middle changes nothing. Kubernetes then
  starts the same job on another node, and it continues from the checkpoint that the
  "latest" file names. The job has a pod failure policy that ignores evictions, so they do
  not use up its retries; its time limit has to allow for them.
- **What a checkpoint costs:** time on the GPU for every save, and the work since the last
  save at every interruption. A shorter interval loses less and saves more often. Spot pays
  while interruptions are rare, so the rate is checked before choosing a machine size.

### Moving to another provider

Stage 3 lists what changes for the model handoff. This is the outline for the whole system.

| Part | What changes | How it moves |
|---|---|---|
| Application code and images | nothing | - |
| Kubernetes manifests (design, not written) | the names of the storage class and of the Spot labels | edit |
| Version files and the production pointer | nothing: they are in Git | - |
| Workflows | the two upload and mark steps, and the `fetch` target (see Stage 3) | edit |
| Storage | the Terraform code and the mount settings | copy only the locked area; new images go to the new provider; the old storage stays readable until its images expire |
| PostgreSQL | the address | dump and restore |
| MongoDB | the address | Atlas moves a cluster between clouds |
| Identities and permissions | rebuilt by hand | - |

- **Configuration and credentials:** addresses in one configuration change; secrets in the
  secret store of the new environment, never in Git.
- **Verification:** For about two weeks the old side serves customers and the new side is a
  test environment. A branch holds its configuration, and real experiments run from it with
  `make verify` until all pass. The two sides do not sync.
- **The switch:** at night. Registration of new experiments and export requests pause for a
  few minutes while the API keeps answering reads. Open analyses finish and the export queue
  empties, because the queue itself is not moved. Then the databases are copied once, and one
  pull request changes the addresses. An experiment runs on the new side before they reopen.
- **Rollback:** revert that pull request. While writes are still paused it loses nothing;
  after they reopen, the new data has to be copied back first.
- **Provider dependencies that remain:** the Terraform code for storage and network, the names
  of the storage driver and of the Spot labels, and the identity setup.
- **Likely work:** about a week to a week and a half of one engineer (estimate), plus asking
  the new provider for GPU quota. No change in application code.

### Costs and risks left out

- Requests and operations on storage, and reads from the cool tier.
- Egress to the internet, and transfer between regions if the storage ever moves.
- The cluster's management fee, the always-on nodes, and a standby server for each database.
- Backups beyond the free amount, logs and monitoring.
- Spot interruptions and times with no Spot capacity; quotas for GPU sizes.
- The storage is locally redundant, in one datacenter: a failure there stops the analysis
  until it returns.

## Stage 5: storage with Terraform

The storage part of the stage 4 design, as code in `infra/`. The task asks for the code and for
three checks. The real deployment and the workflow that deploys are optional extras, and each is
marked as one. The cloud task's placement is a table in this submission, "Where everything
runs" in stage 4, and it is reused here: this stage builds its rows for datasets and models.

### One account, four private containers

- **Decision:** one storage account with the containers `raw-images`, `masks`, `work` and
  `models`. Anonymous access is off for the whole account, and shared keys are off, so every
  request needs an identity. The endpoint itself can still be reached from the internet; closing
  the network is design only, in the table below.
- **Why:** this is the design of stage 4, a working area and a locked area, next to the two
  kinds of images. One account means one place for access rules and one bill line.
- **Alternatives:** one container with prefixes; a second account for the models.
- **Trade-off:** blob versioning and blob soft delete are settings of the whole account. With
  half a million images a day they would keep every deleted image longer and cost more, so both
  are off. The models are protected by the lock on their own container instead.
- A deleted container can be restored for 7 days. A single deleted file cannot.

### The retention rules

| Data | Rule | In the worksheet |
|---|---|---|
| Raw images | cool after 7 days, deleted after 30, counted from creation | hot 7 days, cool through day 30 |
| Masks | deleted after 30 days, never cooled | hot 30 days |
| Models, working area | no rule matches them | models are kept out of image expiration |

- **Why from creation:** an image is written once. Counting from the last change would give the
  same result, and counting from the last read needs access tracking, which adds billed
  operations.
- **Provider difference 1, minimum time in cool:** Azure bills at least 30 days for a file that
  moved to cool. A raw image spends 23 days there, so 7 more days are billed at deletion. At the
  worksheet's rates the alternative policy costs 2,441.41 a month on Azure, not 2,099.61, and
  saves 781.25 against the baseline, not 1,123.05. The calculation is in stage 4.
- **Provider difference 2, timing:** the rules run about once a day, and a new or changed rule
  can take up to 24 hours to start. "Day 7" and "day 30" are therefore approximate, and a file
  can stay a day longer.
- The days are variables, with a check that the delete day is after the cool day.

### The lock on the models

- **Decision:** a time-based retention policy of 180 days on the `models` container. During
  that time a file can be added and read, not changed or deleted.
- The policy is **not locked for good**. A locked policy can never be shortened or removed, so
  locking is a deliberate change, made once through a pull request, when the company is sure.
- 180 days is half a year: a year was judged too long a promise for a small company. After
  it a model can be deleted again.
- **Alternative:** no lock, and trust the access rules alone.
- **Trade-off:** while the policy is unlocked, a person with the right role can remove it,
  and `terraform destroy` removes it too. It protects against a mistake with a file, not
  against deleting the whole environment.

### No `prevent_destroy`

- **Decision:** the account has no `lifecycle { prevent_destroy = true }`. The file says so in
  a comment.
- **Why, and it is the only reason:** this exercise must show a cleanup command, and with the
  setting `terraform destroy` would need a code change first. On its own merits the setting
  should be there.
- **In a real environment** it is added, on the account and on the containers, together with
  a delete lock on the resource group and a policy on `models` that is locked for good.

### Versions

- `required_version` and the provider constraint are in `infra/terraform.tf`. The exact provider
  build is in the committed `.terraform.lock.hcl`, and the checks read it without changing it.
- The exact Terraform version is the image pinned in `infra/Dockerfile`, by tag and digest, so
  Dependabot proposes its updates like for the other images.
- **Alternative:** Terraform installed on every machine and on the runner by a setup action.
- **Trade-off:** one more small Dockerfile. It is a separate file so that a version bump does
  not start the Data/ML workflow.

### Where the checks run

- `make tf-check` runs format, init without a backend, and validate. `make tf-lint` runs TFLint.
  Both run in the job `terraform` of `ci-core-dev.yml`, as the task says: in the Dev workflow.
- That job has **no cloud credentials**, and nothing in it can reach Azure.
- **Alternative for the linter:** leave it out, because `validate` already finds broken code.
  It stays because it finds what `validate` does not, an unused variable or a missing version
  constraint, and it adds only seconds.

### Credentials

- **No key or password exists anywhere.** The account refuses shared keys, and Terraform itself
  signs in with an identity (`storage_use_azuread`).
- **A person** signs in with the Azure CLI. **A CI job** signs in with OIDC: GitHub gives the
  job a short-lived token, and Azure trusts it only for this repository.
- **Two identities, by what the job may do.** The plan of a pull request runs code that nobody
  approved yet, so its identity can only read: the subscription, and the state. The apply
  runs after the merge, in the `production` environment, and only its identity can change
  anything. Azure trusts the first only for a pull request and the second only for that
  environment, so a pull request can never sign in as the one that changes things.
- **Alternative:** one identity for both jobs. It is simpler, and it lets anyone who can push a
  branch change the subscription before a merge.
- GitHub stores four identifiers of the Azure side: the two clients, the tenant and the
  subscription. They are **not credentials**, nobody can sign in with them. They are stored
  as secrets for one reason: GitHub then hides them in every log line.
- **Trade-off:** the hiding works on full values only. Terraform shortens a long resource id in
  its "still working" lines, so the workflow also hides the first part of the subscription id.

### Shared state and locking

- **Decision:** the state is one blob in a separate storage account, reached with an identity
  and not with a key. Terraform locks the blob while a run changes it, so two runs cannot write
  at once. `infra/backend.tf` holds the container and the file name; the account name is given
  at `init`, because it is different in every environment.
- **Why:** a person and the CI job must see the same state, or one would create again what
  the other already created.
- **For production, not built:** blob versioning on the state account so an old state can be
  restored, a delete lock on it, and network rules that let only the runner and the team in.
- The state account was created once, by hand, as the README lists. Terraform cannot create
  the place that holds its own state.

### The deployment workflow (optional extra)

- **Decision:** a separate workflow, `ci-infra.yml`. A pull request that changes `infra/` shows
  the plan. A merge to `main` applies it.
- **How this fits the task text:** the team-support task gives a Terraform change to the Dev
  workflow with "no cloud credentials or apply", and the Terraform task lists a cloud plan and
  apply as optional. Both hold here: the required checks are a job of the Dev workflow with no
  credentials, and the plan and apply are a workflow of their own.
- **The approval is the merge.** Only the owner can merge into `main`, and the plan is in the
  pull request before it. The apply job plans again and then applies; no plan file is passed
  between runs.
- **Alternatives:** apply by a manual button; a required reviewer on the `production`
  environment. The second is the right gate, and GitHub does not offer it for a private
  repository on this plan.
- **Dependabot never starts a real run.** GitHub gives its pull requests no secrets, so a plan
  cannot sign in, and the job is skipped. After a merge the push comes from the person who
  merged, so the apply job looks at the author of the commit. That is reliable because the
  repository allows only rebase and squash merges, which keep the author.
- **Trade-off:** a version bump from the bot is checked by format, validate and lint, and meets
  Azure only at the next change made by a person. The same happens when a person adds a commit
  to the bot's pull request and it is squashed.
- A running job is never cancelled, because it holds the lock on the state. Applies wait in
  their own queue. If two merges wait, GitHub keeps the newer, and it applies both changes.
- The plan takes no lock on the state, because its identity cannot write there. A plan that
  reads the state in the middle of an apply can show a wrong picture; the next run corrects it.
- An apply runs only for the commit that is the head of `main` at that moment. A run of an
  older commit, such as a run that somebody starts again, stops before it changes anything.
- **Known limit:** the workflow starts on changes in `infra/` and in its own file. A change
  to the `tf-plan` or `tf-apply` target in the Makefile is first used by the next such change.
- Who may merge and which merge kinds are allowed are settings of the repository, not code.
  The evidence prints them.

### Charges, and what gets deleted

- **Creating the resources costs almost nothing.** The account, the containers, the rules and
  the lock have no fee of their own; creating them is a few billed operations. Money starts
  with data: storage per GB per month, operations, and the 30-day minimum in cool described
  above.
- At the worksheet's volumes and rates the storage policy costs 2,441.41 a month on Azure
  (stage 4). The real list prices are in [docs/cloud-prices.md](docs/cloud-prices.md).
- **What the rules delete:** every raw image and every mask older than 30 days, for good. There
  is no soft delete for a single file, so a wrong rule cannot be undone.
- **What cleanup deletes:** `terraform destroy` removes the account with everything in it:
  images, working files, and the models too, also inside their 180 days. It first removes the
  retention policy, which Azure allows while the policy is not locked for good. Nothing in
  this code stops it, and that is what `prevent_destroy` above is for.

### External dependencies

- An Azure subscription, and a role that may create a resource group and a storage account.
- A storage account name that is free in all of Azure.
- For the optional deployment: the state account, the two identities that GitHub signs in as,
  each with one trust rule, four secrets and two variables in the repository, and the
  `production` environment.
- Internet access to the Terraform registry, to download the provider.

### How Azure resources keep the interfaces portable

- The application never names an Azure resource. It reads and writes files under a folder, and
  the platform mounts the storage there. Models are found by a version and checked by a digest.
- The Azure-only parts are in `infra/` alone: the account, the rule syntax and the lock.
- **On another provider** the same four areas, the same two rules and the same lock are written
  again with that provider's resources. The outputs keep their meaning: where each area is.

### Built, and design only

| Part | State |
|---|---|
| Account, four containers, public access and shared keys off | built, applied and read back from Azure |
| Retention rules for raw images and masks | built and applied; no file was old enough to see a rule act |
| Lock on `models` | built and applied, unlocked |
| Shared state with locking | built and used; EVIDENCE shows the lock lines and the blob |
| Expiry of old runs and unpromoted candidates in `work` | design only |
| Roles: who may write to `models`, read-only for Dev and the analysis | design only |
| Network rules: service endpoint, deny by default | design only |
| `prevent_destroy`, delete locks, required reviewer | design only, for production |

### An issue I met and how I checked the fix

- **What happened:** after the first real deployment from the laptop, `make tf-check` failed
  with "unable to build authorizer for Storage API ... az: executable file not found".
- **Why:** the deployment saved the connection to the real state in `infra/.terraform`. From
  then on even `init -backend=false` tried to sign in, and the Terraform image has no Azure CLI.
- **Why CI did not show it:** a runner always starts with an empty folder.
- **The fix:** the checks keep their working files in their own folder (`TF_DATA_DIR`), so they
  never see the saved connection.
- **How I checked:** the same command on the same folder, still connected to the real state,
  passed. Both outputs are in EVIDENCE, stage 5, part A.

A second issue, in CI: the first plan was refused by Azure, because GitHub names the repository
in its token with numeric ids and the trust rule had the plain name. The error itself printed
the name that was sent. After the rule was changed the plan passed; both runs are in EVIDENCE,
stage 5, part C. The ids make the rule stricter: a new repository with the same name does not
match it.

## Optional task: failure recovery

### Two failure boundaries, each hit at the same place every time

- **Boundary A, the gap between the databases:** the database step commits its rows to
  PostgreSQL and only then marks the experiment `COMPLETED` in MongoDB. A process that dies
  between the two leaves rows without a completed experiment. The supplied code marks this
  gap itself.
- **Boundary B, the middle of the analysis:** the process dies when the third image starts its
  inference. Two images are done and three are not. This is what a Spot node that is taken
  away looks like.
- **How a failure is injected:** `tests/inject/sitecustomize.py`, a module that Python loads at
  startup when its folder is on `PYTHONPATH`. Only in the run that must fail, it kills the
  process with `SIGKILL` at the chosen place.
- **Why this way:** the kill lands at the same line on every run, and the steps are not changed.
- **Alternatives:** a timed `docker kill` from outside, which lands at a different place each
  run; stopping the MongoDB container, which is a network failure and not a dead process.
- **Trade-off:** the injection knows two details of the pipeline: the word `COMPLETED` and the
  module name of the inference step. If either is renamed, the injection stops firing, and
  the demo fails loudly at its first check.

### Why a retry is safe

- **No duplicate rows:** the table's key is the experiment and the image, and the step writes
  with "insert, or update on conflict". A second write replaces the first.
- **Rows are all or nothing:** the five rows are written in one transaction. A kill in the
  middle of the writes leaves none of them.
- **No false completion:** `COMPLETED` is the last thing written, so a failure before it
  leaves `PENDING`. The database step also refuses to run when a result is missing (B3), and
  a retry with the runner resets the status and removes the old completion fields first.
- **The order has one weak side:** during the gap, and after a failure there, PostgreSQL holds
  rows of an experiment that is not completed. A reader must check the status in MongoDB
  first. The API does: its results endpoint returns rows only when the status is `COMPLETED`.
  Anything that reads the table directly has to do the same.

### When a saved inference output may be used again

- **The rule:** only when the experiment, the image and the model are the same. It is one
  function, `output_is_valid` in `scripts/run_local.py`.
- **Where each identity comes from:** the output file of the inference step already records
  the experiment, the image name and the SHA-256 of the model. It does not record the content
  of the image. So the runner writes a small record next to each output, `inputs.json`, with
  the SHA-256 of the image the output was made from.
- **Valid:** same experiment, same image name, same model digest, same image digest.
- **Computed again:** another model; an image whose content changed under the same name; an
  output that is missing or cut in the middle; a missing record. The record is written only
  after the inference finished, and it is removed before an image is computed again, so it
  never describes an output that is not next to it.
- **Decision:** a flag on the runner, `--resume`. Without it the runner behaves as before and
  computes every image again, which is always safe.
- **Alternatives:** resume always, with no flag; keep the logic in the test only, by copying
  the commands of the steps into it.
- **Trade-off:** the runner hashes every image on each run, and on a resume the model too.
  For five images this is not seen; for the 50 MiB model it is under a second.
- **A change in a shared script:** `scripts/run_local.py` is on Dev's path, so Dev's workflow
  checks this change, and the unit tests of the rule run with Dev's tests.
- **Also not covered:** a change in the code of a step. An output that older code made looks
  valid to this rule. The image that ran the step would be the identity to record, and it
  is not recorded.
- **Not built:** the image digest inside the output file of the inference step itself, which
  is the better place for it, and a report that finds experiments left in the gap.

### Celery export retries

- **How it is today:** the export task has no retry setting. With Celery's defaults a task
  that raises is not run again, and a task is acknowledged when a worker takes it, so a
  worker that dies in the middle loses it. The user asks for the export again.
- **Conflicting reports:** every export of one experiment writes the same file name, and its
  content comes only from the rows in PostgreSQL. Two exports at once write the same content,
  so the last one wins and nothing conflicts.
- **Incomplete reports, what prevents them today:** the API queues an export only when the
  status is `COMPLETED`, and answers 409 otherwise. So an experiment left in the gap of
  boundary A cannot be exported.
- **Two small holes that remain:** the file is written in place, so a reader can see half of
  it for a moment. And the task itself does not look at the status: an export that was
  queued just before a retry started reads rows while the retry replaces them.
- **What would close them, as design only, because the task is the application of Dev:**
  write to a temporary file and rename it; check the status again inside the task;
  acknowledge late with a small bounded number of retries, which is safe because the task
  can run twice.

## Optional task: isolated development on shared infrastructure

The goal is ten people testing at once without ten clusters. So the answer is not a copy of
everything per person. People share the expensive parts, and each part is shared safely by
the name it already uses.

### What is built: an experiment id belongs to who used it first

- **Why this is the key:** every record and every file of an analysis is already stored under
  its experiment id. It is the key of the rows in PostgreSQL, the id of the document in
  MongoDB, and the folder of the working files, the masks and the report. Two people with
  two ids never touch each other's data, in the same databases and the same storage.
- **The hole was two people with the same id:** the second run replaced the first, silently.
- **Decision:** the runner writes an `owner` on the experiment when it registers it, and the
  registration fails when the id exists with another owner. The run stops before it writes a
  file or a row.
- **It is one operation in the database,** so two people at the same moment cannot both win.
  The same owner can run the id again, which a retry needs.
- **No configuration:** the owner is the login name, and the Makefile passes it. Nobody types
  it, and there is no file to keep per person.
- **Where it can surprise:** a run that is started without `make`, such as
  `docker compose run --rm analysis`, runs as the user of the container, `app`, and is
  refused on an id that a person owns. `make verify` and `make recover` make their own ids,
  so they are not affected. A user without a name, as a pod can have, becomes the owner as
  its number.
- **Alternatives:** a rule that an id starts with the person's name, which nothing checks; a
  database and a set of ports per person, which is ten environments again.
- **Trade-off:** this stops mistakes, not a person who lies about the name. In the cluster the
  owner must come from the identity of the namespace, not from a setting; that is design.
- **Not covered:** the name of a training run. Two people who choose the same `RUN` in one
  shared model store replace each other's run. A published version is safe: a version that
  exists is never replaced by other bytes.

### The blueprint for the cluster (design only)

It fits the one cluster of stage 4. Nothing here was deployed.

| Requirement | How |
|---|---|
| Unique versions | each person's image is tagged with the Git commit; a model is a named version |
| Route a request to one person's change | each person has a namespace with their own API and worker; the address of the API includes the namespace |
| Route an analysis or a training run | it runs as a job in the person's namespace, with their image and the model version they name |
| Database records | shared development databases; records separated by experiment id and owner, as built |
| Object keys | one working area; each person writes under their own prefix, and their identity has a role on that prefix only |
| Secrets | none are shared: each namespace has its own identity, and connection settings are per namespace |
| The queue | one small Redis per namespace, so a worker never takes another person's export |
| Quotas | a resource quota per namespace, and default limits for a pod that names none |
| Expiry | finished jobs are removed after a set time; a namespace with no activity for some days is scaled to zero, and removed after more days |

- **Why a namespace per person and not a cluster per person:** the control plane, the regular
  nodes and the databases are paid once. A namespace costs nothing when nothing runs in it.
- **Why shared databases:** an idle database still costs money, and records are already kept
  apart by the experiment id.
- **Alternative:** a preview environment per pull request, created and removed by CI. It is
  cleaner, and it is more to build and to maintain than this team needs now.
- **Kubernetes parts named here:** namespaces, ResourceQuota, LimitRange, a TTL on finished
  Jobs, and NetworkPolicy to keep namespaces from calling each other. A namespace has no
  built-in expiry; it needs a small scheduled job, which is not written.

### Developer A and developer B

| | Developer A, Dev: changes an analysis step | Developer B, Data/ML: tests a candidate model |
|---|---|---|
| Code | branch `a-fix`, image tagged with its commit | training code on branch `b-train` |
| Namespace (design) | `dev-a` | `dev-b` |
| What they run | `make analysis EXPERIMENT=a-fix-1` | `make train RUN=b-exp-1`, `make publish VERSION=b-cand-1 RUN=b-exp-1`, `make analysis EXPERIMENT=b-cand-1-check MODEL=b-cand-1` |
| Records | experiment `a-fix-1`, owner A | experiment `b-cand-1-check`, owner B |
| Files | under `a-fix-1` | under `b-cand-1-check`; the model under version `b-cand-1` |
| Model used | the production model, read-only | the candidate, which production does not see until a promotion |
| If they take the other's id | refused | refused |

Run for real in EVIDENCE: two analyses at the same moment with two models, and a refused id.
The publish and promote steps of B are the handoff of stage 3 and are shown there.

### Shared costs, and what goes to zero

- **Shared, paid once:** the cluster and its regular nodes, the development databases, the
  storage, the registry.
- **Goes to zero when idle:** each person's API and worker, the Spot nodes of the analysis,
  the GPU nodes of training, and notebooks, which stop after an hour (stage 4).
- **Does not go to zero:** the development databases. They are small, and they are one bill
  and not ten.

### Limits on one machine

- The three application services have a memory and a CPU limit in `compose.yaml`, so one
  person's analysis cannot take the whole machine.
- The databases have no limit there, and nothing expires by itself: old experiments stay
  until someone removes them. Both are named above as cluster design.
