# DevOps & MLOps Engineer — Take-Home Assignment

## How to run

This section is the submission's run guide. The assignment text starts below it.

You must have Docker with Compose, and `git`. Nothing else has to be installed on the host.

These tools help, and are not a must:

- `make` gives every command a short name, and `make -n <target>` prints the plain commands
  of a target. For almost every target they also run without `make`.
- `curl` is used by `make smoke` to call the API.
- `gh`, the GitHub CLI, is used only by `make download`, to get a published model from the
  shared model store. Without it, the same files can be saved by hand from the Releases page.
  A run with a published model, such as `make verify MODEL=production`, needs that download
  first, so it needs `gh` logged in with access to this repository. Everything else in this
  guide runs with Dev's fixture model and needs neither.
  In production nobody downloads a model to a laptop: the analysis reads it from object
  storage. If people need models there, they use the tool of that storage (on Azure, `az`).

**Finding a command.** There are two lists, both built from the Makefile itself:

```bash
make help            # every command in one line, by group
make help-all        # the same list, and under each command its settings and an example
```

For example, this is how `make help-all` shows one command:

```text
  analysis         Run the analysis once
                     EXPERIMENT=<id>    name of the run (default: demo-local)
                     MODEL=<version>    a published version or "production" (default: Dev's fixture)
                     OWNER=<name>       default: your login name; an id of another owner is refused
                     ARGS="<flags>"     more flags for scripts.run_local, such as --resume
                     e.g. make analysis EXPERIMENT=run-7 MODEL=production
                     e.g. make analysis EXPERIMENT=run-7 ARGS="--resume"
```

Every setting is given as `NAME=value` after the command.

**The usual order:**

```bash
make up              # build the image, start the databases, the API and the worker, wait until all are healthy
make fixtures        # generate the five test images and the mock model, inside a container
make analysis        # run one analysis; the exit code is nonzero if any step fails
make smoke           # show the API results and queue a Celery export that writes a report
make verify          # run one analysis and check its results in PostgreSQL and MongoDB
make verify-fail     # a wrong expected digest; the target passes only when the check fails
make verify-timeout  # a one-second limit; the target passes only when the analysis is stopped
make down            # stop everything; the data volume is kept
```

- `make recover` kills an analysis at two places, between the two databases and in the
  middle of the run, retries it and verifies the result (the optional failure recovery task).

- The verifier exits with 0 when all checks pass, 1 when a check fails, 2 when the analysis fails
  or the results cannot be read, and 3 on timeout (180 seconds by default). Through `make`, any failure is a nonzero exit code.
- An experiment id belongs to the person who used it first. `make analysis` passes your
  login name as the owner, and a run on an id of another owner is refused. A run that is
  started without `make`, such as `docker compose run --rm analysis`, runs as the user of
  the container, so give it its own experiment id.
- `make test` runs the unit tests of both teams inside their images.
- `make lock` writes `requirements.lock` again. Run it after changing a requirement file.
- `docker compose --profile jobs down --volumes` also deletes the generated data.

**The storage, with Terraform.** The checks need only Docker and reach no cloud:

```bash
make tf-check        # format, init without a backend, validate
make tf-lint         # TFLint
```

A real deployment is optional and is not needed to review this repository. It creates
resources in an Azure subscription, so it costs money once data is stored. The one-time setup
(the place for the Terraform state, the two identities that GitHub signs in as, and what GitHub
has to know), the deployment and the cleanup are all in [infra/README.md](infra/README.md), as
commands to copy.

The commands that train, publish and promote a model are in [models/README.md](models/README.md).
The real output of these commands is in [EVIDENCE.md](EVIDENCE.md).
The reason behind each choice is in [ARCHITECTURE_AND_DECISIONS.md](ARCHITECTURE_AND_DECISIONS.md).

---

You have **48 hours to submit**.

Start with a clean, working baseline. If a requirement is beyond your experience, implement a simplified version and explain the missing production work.

## The system

Camera images pass through preprocessing, mock model inference and database aggregation. MongoDB tracks experiments; PostgreSQL stores results. Dev owns the API, Celery and production analysis steps. Data/ML develops models through notebooks, training and benchmarking. DevOps/MLOps provides the infrastructure and model handoff between them. We run on Azure today and need cost-conscious, portable infrastructure.

## Start here

Follow the [local-development guide](docs/local-development.md) for the supplied services and [CPU training example](examples/model_lifecycle/README.md). Containerization, verification, CI, Terraform storage configuration and a small model handoff are your implementation tasks. The sequential analysis runner and local artifact publication are acceptable.

## Required tasks

### [Containerize the workloads](tasks/containerize-workloads/README.md)
- Run the API, worker and analysis pipeline with Compose.
- Configure connections externally; keep data and models outside images.

### [Verify an experiment](tasks/verify-experiment/README.md)
- Check five results, experiment status, model digest and execution time.
- Demonstrate one failing check.

### [Support notebook-to-model delivery and Dev](tasks/support-teams/README.md)
- Design portable cloud training and demonstrate a small local model handoff.
- Separate Dev's application/analysis delivery from Data/ML's model lifecycle.

### [Plan a cost-conscious cloud deployment](tasks/cloud-deployment/README.md)
- Map serving, analysis, notebook users and training to cloud infrastructure.
- Compare costs using the supplied worksheet and explain portability.

### [Implement storage with Terraform](tasks/cloud-infrastructure/README.md)
- Define private object storage and retention policies for your chosen cloud.
- Validate the configuration locally and in CI; cloud deployment is optional.

## Optional extensions

Choose only what interests you after the required work. Completing every extension is not expected.

- [Add orchestration management layer (Argo/ Airflow etc.)](tasks/argo-orchestration/README.md)
- [Implement a portable training and promotion platform](tasks/training-platform/README.md)
- [Add portable object storage and model caching](tasks/portable-storage-models/README.md)
- [Isolate shared development environments](tasks/dev-isolation/README.md)
- [Demonstrate failure recovery](tasks/failure-recovery/README.md)

## AI use and submission

**You are encouraged to use AI assistants. However, unverified, generic AI output will fail the review.**

Submit your repository with:
- **EVIDENCE.md:** exact run commands, relevant outputs, one failed verification and any setup limits.
- **ARCHITECTURE_AND_DECISIONS.md:** a short paragraph per major choice explaining why, one alternative and the trade-off. Include the cloud task's diagram/table and calculations here; no separate architecture essay is needed.

Explain one issue you encountered and how you verified the fix. Label estimates and incomplete work honestly. Keep generated data, model weights and credentials out of Git. We will discuss your working system, how it supports both teams, and the reasoning behind your cloud choices.
