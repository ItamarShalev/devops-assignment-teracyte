# Evidence

Real commands and their real output, in the order they were run.
Nothing is edited. Where a long output is shortened, the place is marked with `[...]`.
Each stage was recorded when it was built, at the commit that its first lines name. Later
commits changed the files, so a line number inside an older output, such as `Makefile:160`,
is the number at that time.

| Part | What it shows |
|---|---|
| Stage 0 | the starter works as it was received, before any change |
| Stage 1 | the containers: build, start, one analysis, the API and an export, two failures, the limits |
| Stage 2 | the verifier: a pass, a failing check, the time limit |
| Stage 3 | the model handoff, on one machine (part A) and through CI/CD (part B) |
| Stage 4 | nothing: it is design and calculation, and is in the decisions file only |
| Stage 5 | Terraform: the checks (A), a real deployment from a laptop (B), the plan of a pull request (C), the apply after a merge and the cleanup (D) |
| Optional task: failure recovery | an analysis killed at two places, and retried |
| Optional task: isolated development | two people at once on the same databases, and a refused id |
| Final checks | every command of the run guide once, from a fresh clone |

## Stage 0: the starter as received, before any change

Date: 2026-11-29. Machine: WSL 2.

### Tool versions

```bash
docker --version && docker compose version && make --version | head -1 && python3 --version
```

```text
Docker version 29.9.1, build dfc520d
Docker Compose version v5.6.0
GNU Make 4.4.1
Python 3.14.4
```

The starter guide asks for Python 3.11 or newer and Docker with Compose.

### Supporting services

```bash
docker compose up -d --wait
```

```text
[+] up 38/38
 ✔ Image postgres:16-alpine                        Pulled      103.3s
 ✔ Image redis:7-alpine                            Pulled       63.5s
 ✔ Image mongo:7                                   Pulled      158.2s
 ✔ Network devops-assignment-teracyte_default      Created       0.0s
 ✔ Container devops-assignment-teracyte-redis-1    Healthy       2.6s
 ✔ Container devops-assignment-teracyte-postgres-1 Healthy       2.6s
 ✔ Container devops-assignment-teracyte-mongo-1    Healthy       4.1s
```

The three images were pulled for the first time, which is where the long times come from.
All three services reached `Healthy`.

### Starter tests

Dependencies were installed with `python -m pip install -r requirements-local.txt` in a virtual environment.

```bash
python -m pytest -q
```

```text
......                                                        [100%]
6 passed in 0.14s
```

### One full analysis run with the sequential runner

```bash
time python -m scripts.run_local --experiment-id demo-local
```

```text
{"experiment_id": "demo-local", "image_id": "image-001", "mask_path": "/home/tester/workspace/devops-assignment-teracyte/data/objects/masks/demo-local/image-001.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156788, "duration_seconds": 0.492}
{"experiment_id": "demo-local", "image_id": "image-001", "foreground_fraction": 0.501758, "mean_intensity": 191.511, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.165}
{"experiment_id": "demo-local", "image_id": "image-002", "mask_path": "/home/tester/workspace/devops-assignment-teracyte/data/objects/masks/demo-local/image-002.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156781, "duration_seconds": 0.523}
{"experiment_id": "demo-local", "image_id": "image-002", "foreground_fraction": 0.501757, "mean_intensity": 191.519, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.16}
{"experiment_id": "demo-local", "image_id": "image-003", "mask_path": "/home/tester/workspace/devops-assignment-teracyte/data/objects/masks/demo-local/image-003.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156823, "duration_seconds": 0.476}
{"experiment_id": "demo-local", "image_id": "image-003", "foreground_fraction": 0.501764, "mean_intensity": 191.473, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.156}
{"experiment_id": "demo-local", "image_id": "image-004", "mask_path": "/home/tester/workspace/devops-assignment-teracyte/data/objects/masks/demo-local/image-004.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3157034, "duration_seconds": 0.52}
{"experiment_id": "demo-local", "image_id": "image-004", "foreground_fraction": 0.501797, "mean_intensity": 191.5, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.171}
{"experiment_id": "demo-local", "image_id": "image-005", "mask_path": "/home/tester/workspace/devops-assignment-teracyte/data/objects/masks/demo-local/image-005.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156496, "duration_seconds": 0.513}
{"experiment_id": "demo-local", "image_id": "image-005", "foreground_fraction": 0.501712, "mean_intensity": 191.498, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.167}
{"experiment_id": "demo-local", "written": 5}
{"experiment_id": "demo-local", "image_count": 5, "status": "COMPLETED"}

real    0m7.216s
user    0m26.850s
sys     0m1.117s
```

What this run shows:

- Five images were processed and the experiment ended as `COMPLETED`.
- The whole run took 7.2 seconds, including the first generation of the fixtures. The limit in the
  verification task is 180 seconds.
- `mask_path` is an absolute path of this machine. Data generated on the host can be used inside a
  container only if it is mounted at the same path; the starter guide lists this under its known limitations.
- Every result carries the same `model_sha256`, the digest of the generated mock weights file.

### The results in the two databases

```bash
docker compose exec -T postgres psql -U starter -d experiments -c "SELECT experiment_id, count(*) FROM image_metrics GROUP BY experiment_id;"
```

```text
 experiment_id | count 
---------------+-------
 demo-local    |     5
(1 row)
```

```bash
docker compose exec -T mongo mongosh --quiet experiments --eval 'db.experiments.findOne({_id:"demo-local"})'
```

```text
{
  _id: 'demo-local',
  created_at: ISODate('2026-11-29T15:27:41.236Z'),
  image_ids: [ 'image-001', 'image-002', 'image-003', 'image-004', 'image-005' ],
  status: 'COMPLETED',
  completed_at: ISODate('2026-11-29T15:27:46.169Z'),
  result_count: 5
}
```

PostgreSQL holds five rows for the experiment, and MongoDB marks it `COMPLETED` with `result_count: 5`.
About five seconds passed between `created_at` and `completed_at`.

### The API and the Celery export

The API and the worker were started on the host, each in its own terminal, as the starter guide describes.

```bash
curl http://127.0.0.1:8000/experiments/demo-local/results
```

```text
{"experiment_id":"demo-local","status":"COMPLETED","results":[{"image_id":"image-001","foreground_fraction":0.501758,"mean_intensity":191.511,"model_sha256":"70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f"},[...]]}
```

The output is shortened: the same structure repeats for `image-002` to `image-005`.

```bash
curl -X POST http://127.0.0.1:8000/experiments/demo-local/exports
```

```text
{"task_id":"6f038343-8c77-4061-9684-20f6df20c72e","status":"QUEUED"}
```

```bash
head -5 data/objects/reports/demo-local.json
```

```text
{
  "experiment_id": "demo-local",
  "results": [
    {
      "image_id": "image-001",
```

The API returned the five results and the export was queued. A report file for the experiment existed
afterwards. The worker's log, which would tie the file to this task, was not recorded in this run.
This is the starting point: the starter runs on the host before any change.

## Stage 1: the workloads in containers

Date: 2026-11-30. Machine: WSL 2. A fresh clone of this repository at commit `96dc96b`, in a new folder,
with a new Compose project and an empty data volume. The Docker build cache of the machine was kept.
Lines that only report container state are cut and marked with `[...]`.

### Build and start the services

```bash
git clone git@github.com:ItamarShalev/devops-assignment-teracyte.git devops-assignment-teracyte-clean
cd devops-assignment-teracyte-clean
```

```bash
make up
```

```text
docker compose up --detach --build --wait
[...]
 Container devops-assignment-teracyte-clean-postgres-1 Healthy
 Container devops-assignment-teracyte-clean-worker-1 Started
 Container devops-assignment-teracyte-clean-mongo-1 Healthy
 Container devops-assignment-teracyte-clean-api-1 Started
 Container devops-assignment-teracyte-clean-postgres-1 Healthy
 Container devops-assignment-teracyte-clean-redis-1 Healthy
 Container devops-assignment-teracyte-clean-mongo-1 Healthy
 Container devops-assignment-teracyte-clean-api-1 Healthy
 Container devops-assignment-teracyte-clean-worker-1 Healthy
```

The build log is cut. The image layers came from the local Docker build cache, so this is not a cold build
time. `--wait` returned when all five services were healthy.

```bash
docker compose ps --format 'table {{.Service}}\t{{.Status}}'
```

```text
SERVICE    STATUS
api        Up 11 seconds (healthy)
mongo      Up 14 seconds (healthy)
postgres   Up 15 seconds (healthy)
redis      Up 15 seconds (healthy)
worker     Up 12 seconds (healthy)
```

### Generate the fixtures

```bash
make fixtures
```

```text
docker compose run --rm analysis python -m scripts.generate_mock_data
[...]
{"image_ids": ["image-001", "image-002", "image-003", "image-004", "image-005"], "model_path": "data/model/model.weights", "width": 3072, "height": 2048}
```

### One analysis run

```bash
make analysis
```

```text
docker compose run --rm analysis python -m scripts.run_local --experiment-id demo-local
[...]
{"experiment_id": "demo-local", "image_id": "image-001", "mask_path": "/app/data/objects/masks/demo-local/image-001.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156788, "duration_seconds": 0.483}
{"experiment_id": "demo-local", "image_id": "image-001", "foreground_fraction": 0.501758, "mean_intensity": 191.511, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.174}
{"experiment_id": "demo-local", "image_id": "image-002", "mask_path": "/app/data/objects/masks/demo-local/image-002.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156781, "duration_seconds": 0.53}
{"experiment_id": "demo-local", "image_id": "image-002", "foreground_fraction": 0.501757, "mean_intensity": 191.519, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.227}
{"experiment_id": "demo-local", "image_id": "image-003", "mask_path": "/app/data/objects/masks/demo-local/image-003.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156823, "duration_seconds": 0.697}
{"experiment_id": "demo-local", "image_id": "image-003", "foreground_fraction": 0.501764, "mean_intensity": 191.473, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.195}
{"experiment_id": "demo-local", "image_id": "image-004", "mask_path": "/app/data/objects/masks/demo-local/image-004.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3157034, "duration_seconds": 0.528}
{"experiment_id": "demo-local", "image_id": "image-004", "foreground_fraction": 0.501797, "mean_intensity": 191.5, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.186}
{"experiment_id": "demo-local", "image_id": "image-005", "mask_path": "/app/data/objects/masks/demo-local/image-005.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156496, "duration_seconds": 0.47}
{"experiment_id": "demo-local", "image_id": "image-005", "foreground_fraction": 0.501712, "mean_intensity": 191.498, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.156}
{"experiment_id": "demo-local", "written": 5}
{"experiment_id": "demo-local", "image_count": 5, "status": "COMPLETED"}
```

Five images, status `COMPLETED`. `mask_path` is under `/app/data`, the mounted volume. In Stage 0 it was a
path of the host.

### The API results and the Celery export

```bash
make smoke
```

```text
curl --fail --silent http://127.0.0.1:8000/experiments/demo-local/results
{"experiment_id":"demo-local","status":"COMPLETED","results":[{"image_id":"image-001","foreground_fraction":0.501758,"mean_intensity":191.511,"model_sha256":"70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f"},[...]]}
# Remove an old report first, so the file found below was written by this export.
docker compose exec -T worker rm -f data/objects/reports/demo-local.json
curl --fail --silent -X POST http://127.0.0.1:8000/experiments/demo-local/exports
{"task_id":"2441fb74-f3cd-499b-b2c3-8f38fef5066f","status":"QUEUED"}
# Poll for the report, up to 30 seconds.
for attempt in $(seq 1 30); do \
	docker compose exec -T worker test -s data/objects/reports/demo-local.json && break; \
	sleep 1; \
done
docker compose exec -T worker test -s data/objects/reports/demo-local.json
docker compose logs --tail 3 worker
worker-1  | [2026-11-30 14:09:02,499: INFO/MainProcess] celery@3e82fb5eb7a0 ready.
worker-1  | [2026-11-30 14:09:27,676: INFO/MainProcess] Task exports.write_report[2441fb74-f3cd-499b-b2c3-8f38fef5066f] received
worker-1  | [2026-11-30 14:09:27,709: INFO/ForkPoolWorker-15] Task exports.write_report[2441fb74-f3cd-499b-b2c3-8f38fef5066f] succeeded in 0.03193271100099082s: 'data/objects/reports/demo-local.json'
```

The first response is shortened: the same structure repeats for `image-002` to `image-005`.
The task id from the API is the one the worker log shows as succeeded. The old report is deleted before the
export is queued, so this export wrote the file. Its first lines:

```bash
docker compose exec -T worker head -n 8 data/objects/reports/demo-local.json
```

```text
{
  "experiment_id": "demo-local",
  "results": [
    {
      "image_id": "image-001",
      "foreground_fraction": 0.501758,
      "mean_intensity": 191.511,
      "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f"
```

### Addresses come from environment variables

```bash
docker compose exec -T api printenv MONGO_URL CELERY_BROKER_URL CELERY_RESULT_BACKEND
```

```text
mongodb://mongo:27017
redis://redis:6379/0
redis://redis:6379/1
```

The addresses use the Compose service names, not `localhost`. `POSTGRES_URL` is set the same way; it is not
printed here because it contains the demo password of the starter.

### The image: user, uv, content and size

```bash
docker compose exec -T api id
```

```text
uid=10001(app) gid=10001(app) groups=10001(app)
```

```bash
docker compose exec -T api sh -c 'command -v uv || echo "uv: not found"'
```

```text
uv: not found
```

```bash
docker run --rm teracyte-runtime sh -c 'ls -A /app; echo "files in /app/data: $(ls -A /app/data | wc -l)"'
```

```text
data
pipelines
requirements.lock
scripts
services
tests
files in /app/data: 0
```

```bash
docker image inspect teracyte-runtime teracyte-train --format '{{index .RepoTags 0}} {{.Size}}'
```

```text
teracyte-runtime:latest 342377590
teracyte-train:latest 342291239
```

```bash
docker run --rm teracyte-runtime du -sh /usr/local/lib/python3.14/site-packages
```

```text
129M	/usr/local/lib/python3.14/site-packages
```

```bash
docker image inspect teracyte-tools --format '{{.Size}}'
```

```text
240822508
```

The containers run as the user `app`, not as root. uv is not in the image.
`/app/data` is empty in the image, so no data or weights are in a layer.
Both images are 342 MB, and 129 MB of that is the libraries. The `tools` stage, which is only Python and
uv, is 241 MB. Earlier the same day, with uv copied into the image, the same command gave 404,982,336 bytes
for the runtime image.

### The lock file check

```bash
make lock-check; echo "exit code: $?"
```

```text
docker build --target tools --tag teracyte-tools .
[...]
git diff --exit-code requirements.lock
exit code: 0
```

The lock matches the requirement files. Then one requirement was added without running `make lock`:

```bash
echo "requests>=2,<3" >> requirements-local.txt
```

```bash
make lock-check; echo "exit code: $?"
```

```text
[...]
git diff --exit-code requirements.lock
+certifi==2026.11.20
+charset-normalizer==3.5.3
+requests==2.34.2
+urllib3==2.8.0
make: *** [Makefile:45: lock-check] Error 1
exit code: 2
```

The check fails and shows the versions that are missing from the lock. The change was reverted afterwards.

### Failure: the smoke check when the worker writes no report

The worker was told to stop taking tasks from its queue, so the export stays queued.

```bash
docker compose exec -T worker python -m celery -A services.api.tasks.celery_app control cancel_consumer celery
```

```text
->  celery@3e82fb5eb7a0: OK
        no longer consuming from celery
```

```bash
make smoke; echo "exit code: $?"
```

```text
curl --fail --silent http://127.0.0.1:8000/experiments/demo-local/results
{"experiment_id":"demo-local","status":"COMPLETED","results":[{"image_id":"image-001","foreground_fraction":0.501758,"mean_intensity":191.511,"model_sha256":"70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f"},[...]]}
# Remove an old report first, so the file found below was written by this export.
docker compose exec -T worker rm -f data/objects/reports/demo-local.json
curl --fail --silent -X POST http://127.0.0.1:8000/experiments/demo-local/exports
{"task_id":"7b0b0808-e05d-4ee6-8cc5-c67f1a439838","status":"QUEUED"}
# Poll for the report, up to 30 seconds.
for attempt in $(seq 1 30); do \
	docker compose exec -T worker test -s data/objects/reports/demo-local.json && break; \
	sleep 1; \
done
docker compose exec -T worker test -s data/objects/reports/demo-local.json
make: *** [Makefile:72: smoke] Error 1
exit code: 2
```

The export was queued, no report appeared in 30 seconds, and the target failed.

### Failure: an analysis with a missing input image

One input image was moved away inside the data volume, then the analysis was run under a new experiment id.

```bash
docker compose run --rm analysis sh -c 'mv data/objects/raw/image-003.png data/objects/raw/image-003.png.off'
```

```bash
make analysis EXPERIMENT=fail-demo; echo "exit code: $?"
```

```text
docker compose run --rm analysis python -m scripts.run_local --experiment-id fail-demo
[...]
FileNotFoundError: [Errno 2] No such file or directory: '/app/data/objects/raw/image-003.png'
[...]
make: *** [Makefile:61: analysis] Error 1
exit code: 2
```

The traceback is cut. The runner stopped at the first failing step and returned 1. `make` reports that as
`Error 1` and itself exits with 2. Both are nonzero, so a CI step that runs `make analysis` fails.

### Resource limits: how they were measured

This part was run in the project folder, not in the fresh clone, on the same machine (24 CPU cores).
All numbers are bytes read from the cgroup files of the containers.

Before the change, with no limits and the Celery default of one process per core, the idle worker:

```bash
docker compose exec -T worker cat /sys/fs/cgroup/memory.peak
```

```text
1006080000
```

After the change the worker log shows two processes:

```text
worker-1  | - *** --- * --- .> concurrency: 2 (prefork)
```

The limit, the peak, the CPU limit and the number of out-of-memory kills, after `make up`,
`make fixtures`, `make analysis` and `make smoke`:

```bash
docker compose exec -T api sh -c 'cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory.peak /sys/fs/cgroup/cpu.max; grep oom_kill /sys/fs/cgroup/memory.events'
```

```text
268435456
115216384
100000 100000
oom_kill 0
```

```bash
docker compose exec -T worker sh -c 'cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory.peak /sys/fs/cgroup/cpu.max; grep oom_kill /sys/fs/cgroup/memory.events'
```

```text
536870912
219844608
100000 100000
oom_kill 0
```

```bash
docker compose run --rm analysis sh -c 'python -m scripts.run_local --experiment-id limits-check > /dev/null; echo "exit code: $?"; cat /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory.peak /sys/fs/cgroup/cpu.max; grep oom_kill /sys/fs/cgroup/memory.events'
```

```text
exit code: 0
536870912
160264192
100000 100000
oom_kill 0
```

| Service | Limit | Peak (bytes / 1,048,576) | Peak / limit |
|---|---|---|---|
| api | 256 MiB, 1 CPU | 110 MiB | 43% |
| worker | 512 MiB, 1 CPU | 210 MiB | 41% |
| analysis | 512 MiB, 1 CPU | 153 MiB | 30% |

The analysis was also timed with different CPU limits and a 512 MiB memory limit. It was run with
`docker run --cpus <n> --memory 512m` and a small timing script that is not in the repository:

```text
cpus=4 exit=0 seconds=13.3 peak_mb=169 cpu_seconds=19.7 throttled_seconds=23.3
cpus=2 exit=0 seconds=11.8 peak_mb=169 cpu_seconds=14.3 throttled_seconds=28.1
cpus=1 exit=0 seconds=13.8 peak_mb=169 cpu_seconds=13.4 throttled_seconds=32.2
```

The column to read is `seconds`: the time is about the same with 1, 2 or 4 CPUs. These are single
runs, so differences of a second or two are noise. `peak_mb` is in units of 1,000,000 bytes and comes
from a different run than the table above.

The Dev workflow also passed with these limits on a GitHub-hosted runner, in pull request 9:
https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46442744236

### Shutdown

```bash
make down
```

```text
docker compose --profile jobs down
[...]
 Network devops-assignment-teracyte-clean_default Removing
 Network devops-assignment-teracyte-clean_default Removed
```

The clone and its data volume were deleted after this run.

### The same commands in CI

At this stage the Dev workflow ran `make test-dev`, `make lock-check`, `make up`, `make fixtures`,
`make analysis` and `make smoke` on a GitHub-hosted runner and uploaded the service logs; the later
stages added their own steps. On that clean runner, the step that
builds the runtime image and runs the unit tests took 15 seconds, and the whole job about 80 seconds.

- Dev workflow run, on pull request 7: https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46432343512
- Data/ML workflow run, on pull request 7: https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46432343760

### Setup limits

- The repository is private, so the CI links open only for people with access.
- The build times above are with a warm Docker cache on my machine; the only cold number is the CI one.
- Tested on Linux (WSL 2) and on the GitHub runner only.

## Stage 2: verify an experiment

Date: 2026-11-30. Machine: WSL 2. A fresh clone of this repository at commit `be1d5a2`, in a new folder,
with a new Compose project and an empty data volume. Most lines about container state and the JSON lines
of the analysis steps are cut and marked with `[...]`.

### Before the timer: services and fixtures

```bash
make up
```

```text
docker compose up --detach --build --wait
[...]
 Container devops-assignment-teracyte-clean-redis-1 Healthy
 Container devops-assignment-teracyte-clean-postgres-1 Healthy
 Container devops-assignment-teracyte-clean-mongo-1 Healthy
 Container devops-assignment-teracyte-clean-api-1 Healthy
 Container devops-assignment-teracyte-clean-worker-1 Healthy
```

```bash
make fixtures
```

```text
docker compose run --rm analysis python -m scripts.generate_mock_data
[...]
{"image_ids": ["image-001", "image-002", "image-003", "image-004", "image-005"], "model_path": "data/model/model.weights", "width": 3072, "height": 2048}
```

The build, the startup of the services and the fixtures all happen here, before the verifier starts its clock.

### A successful verification, with its duration

```bash
make verify; echo "exit code: $?"
```

```text
docker compose run --rm analysis python -m tests.e2e_verify
[...]
experiment: verify-20261130-153029-ad55
expected model digest: 70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f
[...]
PASS  analysis time: 13.4 s, the limit is 180 s
PASS  PostgreSQL rows: found ['image-001', 'image-002', 'image-003', 'image-004', 'image-005']
PASS  model digest: expected 70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f, found ['70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f']
PASS  metric values: foreground_fraction in 0..1, mean_intensity in 0..255
PASS  MongoDB status: found COMPLETED
PASS  MongoDB result_count: found 5
exit code: 0
```

The expected digest is printed before the analysis runs: it is computed from the model file, not from the
results. Five images were analysed in 13.4 seconds, and the limit is 180 seconds.

### A failing verification, with its exit code

```bash
make verify-fail; echo "exit code: $?"
```

```text
docker compose run --rm analysis python -m tests.e2e_verify --expected-sha256 0000000000000000000000000000000000000000000000000000000000000000; \
code=$?; echo "exit code: $code"; test $code -eq 1
[...]
experiment: verify-20261130-153045-c561
expected model digest: 0000000000000000000000000000000000000000000000000000000000000000
[...]
PASS  analysis time: 11.9 s, the limit is 180 s
PASS  PostgreSQL rows: found ['image-001', 'image-002', 'image-003', 'image-004', 'image-005']
FAIL  model digest: expected 0000000000000000000000000000000000000000000000000000000000000000, found ['70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f']
PASS  metric values: foreground_fraction in 0..1, mean_intensity in 0..255
PASS  MongoDB status: found COMPLETED
PASS  MongoDB result_count: found 5
exit code: 1
exit code: 0
```

The expected digest is wrong on purpose. The analysis itself passes, the digest check fails, and the
verifier exits with 1: that is the first `exit code` line. The second one is the exit code of `make`:
the target passes only when the verifier fails with 1.

### The time limit stops the analysis

```bash
make verify-timeout; echo "exit code: $?"
```

```text
docker compose run --rm analysis python -m tests.e2e_verify --timeout 1; \
code=$?; echo "exit code: $code"; test $code -eq 3
[...]
experiment: verify-20261130-153100-55b5
expected model digest: 70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f
FAIL  timeout: stopped after 1.0 s, the limit is 1 s
exit code: 3
exit code: 0
```

With a limit of one second the verifier stops the analysis after 1.0 s and exits with 3.

### The same commands in CI

The Dev workflow runs `make verify`, `make verify-fail` and `make verify-timeout` after the smoke check.
The run on `main` at the same commit:
https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46450773862

The clone and its data volume were deleted after this run.

## Stage 3: model handoff between Data/ML and Dev

This stage has two parts. Part A is the handoff on one machine, command by command. Part B is the same
flow through CI/CD on GitHub, with a real pull request or run for every step.

### Part A: the handoff on one machine

- Date: 2026-12-01. Machine: WSL 2.
- A fresh clone of `main` at commit `cea81e1`, in a new folder, with empty volumes.
- Before these commands: `make up` and `make fixtures`. Production named `v2`.
- `[...]` marks cut lines: a command being built or started, and what each step prints per image.

#### 1. Train and evaluate: the benchmark

```bash
make train RUN=exp-3; echo "exit code: $?"
```

```text
[...]
{"baseline_test_mse": 2.6468672472, "dataset": "synthetic-linear-v1", "seed": 2026, "test_mse": 0.000111415, "test_rows": 64, "train_rows": 128}
exit code: 0
```

The benchmark: the test MSE of the model is 0.000111415. The baseline, which always predicts the mean,
gets 2.6468672472.

#### 2. Publish: a candidate with its handoff metadata

```bash
make publish VERSION=v3 RUN=exp-3; echo "exit code: $?"
```

```text
[...]
cat models/candidates/v3.json
{
  "version": "v3",
  "run": "exp-3",
  "artifact": "v3/model.json",
  "sha256": "40bfe02753cb2b202f626f9d672dc49be7f780d7b17542cb9b8986604d48b10f",
  "format": "toy-linear-v1",
  "input": "array of shape (n, 2), columns: feature_a, feature_b",
  "output": "vector of shape (n,), one prediction per row",
  "evaluation": {
    "baseline_test_mse": 2.6468672472,
    "dataset": "synthetic-linear-v1",
    "seed": 2026,
    "test_mse": 0.000111415,
    "test_rows": 64,
    "train_rows": 128
  }
}
exit code: 0
```

This file is the handoff: the version, where the artifact is, its digest, what goes in and out, and the
evaluation. Before it is written, the tool loads the model with the supplied `load_model` and predicts
with the supplied `predict`. Publishing selected nothing: step 4 shows the pointer still on `v2`.

#### 3. Rejected handoff: the score is over the limit

```bash
make publish VERSION=v4 RUN=exp-3 MAX_MSE=0.00001; echo "exit code: $?"
ls models/candidates
```

```text
[...]
test MSE 0.000111415 is above the limit 1e-05
make: *** [Makefile:160: publish] Error 1
exit code: 2
v3.json
```

The model was refused before it became a candidate: there is no `v4.json`.

#### 4. Rejected handoff: the file in the store was changed

One byte was added to `/model-store/v3/model.json`. Then:

```bash
make promote VERSION=v3; echo "exit code: $?"
git status --short models
cat models/production.env
```

```text
[...]
digest mismatch: the metadata says 40bfe02753cb2b202f626f9d672dc49be7f780d7b17542cb9b8986604d48b10f, the file is c4677ae3794cbeae5a61746b28936556378bc3bc7bacc20594badfd3106a9576
make: *** [Makefile:173: promote] Error 1
exit code: 2
?? models/candidates/
MODEL_VERSION=v2
MODEL_ARTIFACT=v2/model.json
MODEL_SHA256=40bfe02753cb2b202f626f9d672dc49be7f780d7b17542cb9b8986604d48b10f
```

The gate refused the version before it was selected. The pointer did not change: production still
named `v2`. The byte was then removed again.

#### 5. Promotion

```bash
make promote VERSION=v3; echo "exit code: $?"
git status --short models
```

```text
[...]
cat models/production.env
MODEL_VERSION=v3
MODEL_ARTIFACT=v3/model.json
MODEL_SHA256=40bfe02753cb2b202f626f9d672dc49be7f780d7b17542cb9b8986604d48b10f
exit code: 0
 M models/production.env
?? models/releases/v3.json
```

The gate passed, so the pointer names `v3` and its version file moved from `candidates` to `releases`.
These are two changes in the working folder. A person commits them and opens a pull request; that review
is the approval. Here they were not committed: this `v3` was only for this run.

#### 6. The selected digest in the pipeline results

```bash
make verify MODEL=production; echo "exit code: $?"
```

```text
[...]
experiment: verify-20261130-221519-0160
model: /model-store/v3/model.json
expected model digest: 40bfe02753cb2b202f626f9d672dc49be7f780d7b17542cb9b8986604d48b10f
[...]
PASS  analysis time: 11.9 s, the limit is 180 s
PASS  PostgreSQL rows: found ['image-001', 'image-002', 'image-003', 'image-004', 'image-005']
PASS  model digest: expected 40bfe02753cb2b202f626f9d672dc49be7f780d7b17542cb9b8986604d48b10f, found ['40bfe02753cb2b202f626f9d672dc49be7f780d7b17542cb9b8986604d48b10f']
PASS  metric values: foreground_fraction in 0..1, mean_intensity in 0..255
PASS  MongoDB status: found COMPLETED
PASS  MongoDB result_count: found 5
exit code: 0
```

```bash
make analysis MODEL=v3 EXPERIMENT=with-v3
docker compose exec -T postgres psql -U starter -d experiments -c "SELECT experiment_id, count(*), min(model_sha256) AS model_sha256 FROM image_metrics WHERE experiment_id = 'with-v3' GROUP BY experiment_id;"
```

```text
[...]
{"experiment_id": "with-v3", "image_count": 5, "status": "COMPLETED"}
 experiment_id | count |                           model_sha256
---------------+-------+------------------------------------------------------------------
 with-v3       |     5 | 40bfe02753cb2b202f626f9d672dc49be7f780d7b17542cb9b8986604d48b10f
(1 row)
```

The analysis ran with the selected model, chosen by a flag, and its digest is in all five result rows.
All versions here have the same digest, because they come from the same training code and data. So the
line `model: /model-store/v3/model.json` is what shows that `v3` was selected, and the digest line
shows that the file matched Git. The
image step is a mock: it records the digest of the model and does not use its weights, so this shows
selection and not accuracy.

The clone and its volumes were deleted after this run.

### Part B: the same flow in CI/CD

Date: 2026-11-30 and 2026-12-01. The flow below took version `v2` from training to production on GitHub.
Every step has a real run or pull request in this repository.

| Step | Who starts it | What runs | Example |
|---|---|---|---|
| 1. Train, publish, upload a candidate | a person, with the button | job `train` of `ci-data-ml` | [run 46521701094](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46521701094) |
| 2. Propose the candidate | a person: a pull request with `models/candidates/v2.json` | `ci-data-ml` only | pull request 14, [run](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46521930752) |
| 3. Promote | a person: `make download VERSION=v2`, `make promote VERSION=v2`, then a pull request | both workflows | pull request 17, [data-ml](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46523309524), [core-dev](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46523309713) |
| 4. Mark the release | the merge of step 3 | job `release` of `ci-data-ml` | [run 46523956972](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46523956972) |

#### Step 1: the `train` job

Started from the Actions tab with `run=exp-2` and `version=v2`.

```bash
gh run view 46521701094 --json jobs --jq '.jobs[]|select(.name=="train")|.steps[]|"\(.name): \(.conclusion)"'
gh release list
```

```text
Set up job: success
Check out the code: success
Train and evaluate the model: success
Publish it as a candidate: success
Check the candidate in the model store: success
Upload the candidate to the shared model store: success
Collect the model and its evaluation: success
Keep the candidate file, the model and its evaluation: success
Post Check out the code: success
Complete job: success
Model v2	Pre-release	model-v2	2026-11-30T21:55:42Z
Model v1	Latest	model-v1	2026-11-30T19:43:10Z
```

The job ran the same `make` targets as Part A. The model is in the shared model store as a pre-release.
Nothing was selected for production.

#### Step 2: a pull request with only the candidate file

Only `ci-data-ml` ran. From the log of its `checks` job, step "Download every candidate and check it":

```text
mkdir -p data/downloads/v2
gh release download model-v2 --dir data/downloads/v2 --clobber
folder=$(realpath "${FROM:-data/downloads/v2}"); \
docker compose run --rm --volume "$folder":/download:ro train \
	python -m scripts.handoff install --version v2 --source /download
{
  "version": "v2",
  "gate": "passed",
  "artifact": "v2/model.json",
  "sha256": "40bfe02753cb2b202f626f9d672dc49be7f780d7b17542cb9b8986604d48b10f",
  "test_mse": 0.000111415,
  "max_mse": 0.001,
  "installed": true
}
```

The runner started with an empty store. It downloaded the model and checked it against the digest in the
candidate file. The API image was not built.

#### Step 3: the promotion pull request

Both workflows ran. From the log of the `app` job of `ci-core-dev`, step "Verify the analysis with the
production model":

```text
PASS  analysis time: 13.2 s, the limit is 180 s
PASS  PostgreSQL rows: found ['image-001', 'image-002', 'image-003', 'image-004', 'image-005']
PASS  model digest: expected 40bfe02753cb2b202f626f9d672dc49be7f780d7b17542cb9b8986604d48b10f, found ['40bfe02753cb2b202f626f9d672dc49be7f780d7b17542cb9b8986604d48b10f']
PASS  metric values: foreground_fraction in 0..1, mean_intensity in 0..255
PASS  MongoDB status: found COMPLETED
PASS  MongoDB result_count: found 5
```

Dev's checks ran the analysis with the model that the pull request selects, before it was merged.

#### Step 4: after the merge

```bash
gh run view 46523956972 --json jobs --jq '.jobs[]|"\(.name): \(.conclusion)"'
gh release list
```

```text
checks: success
train: skipped
release: success
Model v2	Latest	model-v2	2026-11-30T21:55:42Z
Model v1		model-v1	2026-11-30T19:43:10Z
```

The shared model store now says the same as Git: `v2` is the release that production uses.

#### Which workflow owns which change

| Kind of change | Pull request | `ci-core-dev` | `ci-data-ml` | Run |
|---|---|---|---|---|
| Application: one comment in `services/api/main.py` | 15 | ran | - | [core-dev](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46521984129) |
| Analysis: one comment in `pipelines/steps/preprocess/run.py` | 16 | ran | - | [core-dev](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46522006115) |
| Training | none, from the button | - | job `train` | [data-ml](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46521701094) |
| Model-only publication | 14 | - | ran | [data-ml](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46521930752) |
| Shared: handoff tool, Makefile, Compose, workflows | 11 | ran | ran | [core-dev](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46521286591), [data-ml](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46521286637) |

Pull requests 15 and 16 were routing demonstrations. Each changed one comment line and was closed without
a merge, so no code of Dev changed. The runs of pull request 11 are the ones on `main` after its merge.
A pull request that changes only the training code was not opened; the row for training shows the job
that trains.

## Stage 5: storage with Terraform

Date: 2026-12-01. Machine: WSL 2. Terraform 1.17.2, provider `hashicorp/azurerm` 5.15.0.
Part A is what the task asks for. Parts B and C are the optional real deployment, in an Azure
subscription that I own: B from this machine, C through GitHub. In every output the subscription id is replaced with `<subscription-id>`.

### Part A: format, init and validate

The task names three commands, run from `infra/`:

```bash
terraform fmt -check -recursive
terraform init -backend=false
terraform validate
```

First, the three commands as the task writes them, in a fresh clone of the pull request
branch at its commit `8abc79e` (the rebase merge gave the same change another hash on
`main`), with Terraform 1.17.2 installed on the machine:

```bash
terraform fmt -check -recursive; echo "exit code: $?"
terraform init -backend=false; echo "exit code: $?"
terraform validate; echo "exit code: $?"
```

```text
exit code: 0
Initializing provider plugins...
- Reusing version 5.15.0 of hashicorp/azurerm from the dependency lock file
- Installing hashicorp/azurerm v5.15.0...
- Installed hashicorp/azurerm v5.15.0 (signed by HashiCorp)

Terraform has been successfully initialized!
[...]
exit code: 0
Success! The configuration is valid.

exit code: 0
```

Second, the same three through `make`, which is what CI runs.
`make tf-check` runs exactly these three, in the Terraform image that `infra/Dockerfile` pins,
so a clean machine needs only Docker. It adds two flags to `init`: no questions, and the lock
file is only read.

```bash
make tf-check
```

```text
docker build --target terraform --tag teracyte-terraform - < infra/Dockerfile
[...]
docker run --rm --user $(id -u):$(id -g) --env HOME=/tmp --env TF_DATA_DIR=.terraform/check --volume "/home/tester/workspace/devops-assignment-teracyte/infra":/infra --workdir /infra teracyte-terraform fmt -check -recursive
# The lock file is only read: a provider that it does not name fails the check.
docker run --rm --user $(id -u):$(id -g) --env HOME=/tmp --env TF_DATA_DIR=.terraform/check --volume "/home/tester/workspace/devops-assignment-teracyte/infra":/infra --workdir /infra teracyte-terraform init -backend=false -input=false -lockfile=readonly
Initializing provider plugins...
- Reusing version 5.15.0 of hashicorp/azurerm from the dependency lock file
- Installing hashicorp/azurerm v5.15.0...
- Installed hashicorp/azurerm v5.15.0 (signed by HashiCorp)

Terraform has been successfully initialized!
[...]
docker run --rm --user $(id -u):$(id -g) --env HOME=/tmp --env TF_DATA_DIR=.terraform/check --volume "/home/tester/workspace/devops-assignment-teracyte/infra":/infra --workdir /infra teracyte-terraform validate
Success! The configuration is valid.
```

`fmt -check` prints nothing when every file is formatted. No check was blocked by the network:
the provider was downloaded from the Terraform registry.

The linter is an extra check. It also prints nothing when it finds nothing:

```bash
make tf-lint; echo "exit code: $?"
```

```text
docker build --target tflint --tag teracyte-tflint - < infra/Dockerfile
[...]
# The folder is mounted read-only: the linter only reads the files.
docker run --rm --volume "/home/tester/workspace/devops-assignment-teracyte/infra":/data:ro teracyte-tflint
exit code: 0
```

What Git tracks and what it ignores in `infra/`:

```bash
git status --short --ignored infra
```

```text
!! infra/.terraform/
```

```bash
git ls-files infra
```

```text
infra/.terraform.lock.hcl
infra/Dockerfile
infra/backend.tf
infra/lifecycle.tf
infra/outputs.tf
infra/providers.tf
infra/storage.tf
infra/terraform.tf
infra/terraform.tfvars
infra/terraform.tfvars.example
infra/variables.tf
```

The lock file is tracked. The downloaded provider and the local copy of the backend settings
are in `infra/.terraform/`, which Git ignores. In part B the state is not on this machine at all.

**A check that failed, and the fix.** After the real deployment of part B, the same check
failed on this machine, before the Makefile had `TF_DATA_DIR`:

```bash
make tf-check
```

```text
[...]
docker run --rm --user $(id -u):$(id -g) --env HOME=/tmp --volume "/home/tester/workspace/devops-assignment-teracyte/infra":/infra --workdir /infra teracyte-terraform init -backend=false -input=false -lockfile=readonly
╷
│ Error: unable to build authorizer for Storage API: could not configure AzureCli Authorizer: could not parse Azure CLI version: launching Azure CLI: exec: "az": executable file not found in $PATH
│ 
│ 
╵
make: *** [Makefile:260: tf-check] Error 1
```

The folder was still connected to the real state, so `init` tried to sign in. With the checks
in their own folder, the output at the top of this part is the passing run, from the same
folder in the same state. The reason is in the decisions file, stage 5.

### Example inputs

`infra/terraform.tfvars.example`, with no credentials in it:

```hcl
storage_account_name = "cellanalysis001"

location = "swedencentral"

raw_cool_after_days    = 7
raw_delete_after_days  = 30
mask_delete_after_days = 30
model_lock_days        = 180
```

### Which resource and which rule serve which data

| Data | Container (`azurerm_storage_container.this`) | Lifecycle rule (`azurerm_storage_management_policy.retention`) | Other protection |
|---|---|---|---|
| Raw images | `raw-images` | `raw-images-cool-then-delete`: cool after 7 days, deleted after 30 | - |
| Masks | `masks` | `masks-delete`: deleted after 30 days, never cooled | - |
| Model artifacts of production | `models` | none | `azurerm_storage_container_immutability_policy.models`: 180 days, not locked for good |
| Runs, candidates, datasets in use | `work` | none | - |

All four are private containers of one account, `azurerm_storage_account.main`, where public
access and shared keys are turned off. Where the storage sits in the whole design is the
table "Where everything runs" in [ARCHITECTURE_AND_DECISIONS.md](ARCHITECTURE_AND_DECISIONS.md),
the placement table of the cloud task.

### Part B: a real deployment and cleanup from this machine (optional)

**Charges, read before the run.** Azure retail prices API, region Sweden Central, read on
2026-12-01: hot locally redundant storage 0.0184 USD per GB per month, write operations 0.05 USD
per 10,000, other operations 0.004 USD per 10,000. The run stored no data and lived for about ten
minutes, so the expected charge is below one cent (my estimate from these prices, not a bill).

The sign-in is the Azure CLI session of my own user. The subscription id is read from that
session and is not written to any file:

```bash
export ARM_SUBSCRIPTION_ID=$(az account show --query id --output tsv)
terraform init -input=false -lockfile=readonly -backend-config=resource_group_name=rg-terraform-state -backend-config=storage_account_name=tfstate7c3dba01
```

```text
[...]
- Reusing version 5.15.0 of hashicorp/azurerm from the dependency lock file
- Using previously-installed hashicorp/azurerm v5.15.0

Terraform has been successfully initialized!
```

```bash
terraform plan -input=false -no-color -lock-timeout=5m
```

```text
Acquiring state lock. This may take a few moments...
[...]
  # azurerm_resource_group.storage will be created
  # azurerm_storage_account.main will be created
  # azurerm_storage_container.this["masks"] will be created
  # azurerm_storage_container.this["models"] will be created
  # azurerm_storage_container.this["raw-images"] will be created
  # azurerm_storage_container.this["work"] will be created
  # azurerm_storage_container_immutability_policy.models will be created
  # azurerm_storage_management_policy.retention will be created
[...]
Plan: 8 to add, 0 to change, 0 to destroy.
[...]
Releasing state lock. This may take a few moments...
```

Only the eight header lines of the plan are kept here; the attributes under each are cut.

```bash
terraform apply -input=false -auto-approve -no-color -lock-timeout=5m
```

```text
[...]
azurerm_resource_group.storage: Creation complete after 2m4s [id=/subscriptions/<subscription-id>/resourceGroups/rg-cellanalysis7c3dba01]
azurerm_storage_account.main: Creating...
[...]
azurerm_storage_container_immutability_policy.models: Creation complete after 3s [id=/subscriptions/<subscription-id>/resourceGroups/rg-cellanalysis7c3dba01/providers/Microsoft.Storage/storageAccounts/cellanalysis7c3dba01/blobServices/default/containers/models/immutabilityPolicies/default]
Releasing state lock. This may take a few moments...

Apply complete! Resources: 8 added, 0 changed, 0 destroyed.

Outputs:

blob_endpoint = "https://cellanalysis7c3dba01.blob.core.windows.net/"
container_urls = {
  "masks" = "https://cellanalysis7c3dba01.blob.core.windows.net/masks"
  "models" = "https://cellanalysis7c3dba01.blob.core.windows.net/models"
  "raw-images" = "https://cellanalysis7c3dba01.blob.core.windows.net/raw-images"
  "work" = "https://cellanalysis7c3dba01.blob.core.windows.net/work"
}
resource_group_name = "rg-cellanalysis7c3dba01"
storage_account_name = "cellanalysis7c3dba01"
```

**What Azure itself says was created.** These read the settings back from Azure, not from Terraform:

```bash
az storage account show --name cellanalysis7c3dba01 --resource-group rg-cellanalysis7c3dba01 --output json --query '{location:location, kind:kind, sku:sku.name, accessTier:accessTier, allowBlobPublicAccess:allowBlobPublicAccess, allowSharedKeyAccess:allowSharedKeyAccess, httpsOnly:enableHttpsTrafficOnly, minimumTlsVersion:minimumTlsVersion}'
```

```text
{
  "accessTier": "Hot",
  "allowBlobPublicAccess": false,
  "allowSharedKeyAccess": false,
  "httpsOnly": true,
  "kind": "StorageV2",
  "location": "swedencentral",
  "minimumTlsVersion": "TLS1_2",
  "sku": "Standard_LRS"
}
```

```bash
az storage container-rm list --storage-account cellanalysis7c3dba01 --resource-group rg-cellanalysis7c3dba01 --output table --query '[].{name:name, publicAccess:publicAccess, hasImmutabilityPolicy:hasImmutabilityPolicy}'
az storage container immutability-policy show --account-name cellanalysis7c3dba01 --resource-group rg-cellanalysis7c3dba01 --container-name models --output json --query '{days:immutabilityPeriodSinceCreationInDays, state:state}'
```

```text
Name        PublicAccess    HasImmutabilityPolicy
----------  --------------  -----------------------
masks       None            False
models      None            True
raw-images  None            False
work        None            False
{
  "days": 180,
  "state": "Unlocked"
}
```

```bash
az storage account management-policy show --account-name cellanalysis7c3dba01 --resource-group rg-cellanalysis7c3dba01 --output json --query 'policy.rules[].{name:name, prefix:definition.filters.prefixMatch, actions:definition.actions.baseBlob}'
```

```text
[
  {
    "actions": {
      "delete": {
        "daysAfterCreationGreaterThan": 30.0,
        [...]
      },
      [...]
      "tierToCool": {
        "daysAfterCreationGreaterThan": 7.0,
        [...]
      },
      "tierToHot": null
    },
    "name": "raw-images-cool-then-delete",
    "prefix": [
      "raw-images/"
    ]
  },
  {
    "actions": {
      "delete": {
        "daysAfterCreationGreaterThan": 30.0,
        [...]
      },
      [...]
      "tierToCool": null,
      "tierToHot": null
    },
    "name": "masks-delete",
    "prefix": [
      "masks/"
    ]
  }
]
```

No rule names `models/` or `work/`, so nothing there expires.

**The shared state.** The state is one blob in the state account, and it is free again after the run:

```bash
az storage blob list --account-name tfstate7c3dba01 --container-name tfstate --auth-mode login --output table --query '[].{name:name, bytes:properties.contentLength, lease:properties.lease.state}'
```

```text
Name             Bytes    Lease
---------------  -------  ---------
storage.tfstate  25034    available
```

The lines "Acquiring state lock" and "Releasing state lock" in the outputs above are the lock on this blob.

**Cleanup.** The first try failed before it changed anything, because the name lookup of this
machine timed out:

```bash
terraform destroy -input=false -auto-approve -no-color -lock-timeout=5m
```

```text
Error: executing request: Get "https://tfstate7c3dba01.blob.core.windows.net/tfstate/storage.tfstate": dial tcp: lookup tfstate7c3dba01.blob.core.windows.net on 10.255.255.254:53: read udp 10.255.255.254:51046->10.255.255.254:53: i/o timeout
```

The same command again, a minute later:

```text
[...]
azurerm_storage_management_policy.retention: Destruction complete after 2s
azurerm_storage_container_immutability_policy.models: Destruction complete after 3s
azurerm_storage_container.this["models"]: Destruction complete after 1s
azurerm_storage_container.this["masks"]: Destruction complete after 1s
azurerm_storage_container.this["work"]: Destruction complete after 1s
azurerm_storage_container.this["raw-images"]: Destruction complete after 3s
azurerm_storage_account.main: Destruction complete after 4s
[...]
azurerm_resource_group.storage: Destruction complete after 29s
Releasing state lock. This may take a few moments...

Destroy complete! Resources: 8 destroyed.
```

```bash
az group exists --name rg-cellanalysis7c3dba01
terraform state list | wc -l
```

```text
false
0
```

The resource group is gone and the state lists no resource.

### Part C: the plan of a pull request, in GitHub (optional)

Pull request 21 changes `infra/`, so the workflow `ci-infra` planned it. The job signs in with
OIDC and reads the same state blob as part B.

**The first runs failed, and why.** Azure refused the token of the job:

```bash
gh run view 46570540373 --log-failed
```

```text
[...]
Initializing the backend...
╷
│ Error: Failed to get existing workspaces: listing blobs: executing request: authorizing request: clientCredentialsToken: received HTTP status 401 with response: {"error":"invalid_client","error_description":"AADSTS700213: No matching federated identity record found for presented assertion subject 'repo:ItamarShalev@31468201/devops-assignment-teracyte@1476807908:pull_request'. [...]
╵
make: *** [Makefile:288: tf-init] Error 1
```

GitHub names this repository in the token with the numeric ids of the owner and of the
repository. The trust rule in Azure had the plain name. This prints what GitHub sends:

```bash
gh api repos/ItamarShalev/devops-assignment-teracyte/actions/oidc/customization/sub
```

```text
{"use_default":true,"use_immutable_subject":true,"sub_claim_prefix":"repo:ItamarShalev@31468201/devops-assignment-teracyte@1476807908"}
```

After the two trust rules in Azure were changed to that prefix, the next run passed:

```bash
gh run view 46570898895 --json jobs --jq '.jobs[] | "\(.name): \(.conclusion)"'
```

```text
plan: success
apply: skipped
```

From the log of the job `plan`, [run 46570898895](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46570898895):

```text
  ARM_CLIENT_ID: ***
  ARM_TENANT_ID: ***
  ARM_SUBSCRIPTION_ID: ***
[...]
Initializing the backend...

Successfully configured the backend "azurerm"! Terraform will automatically
use this backend unless the backend configuration changes.
[...]
  # azurerm_resource_group.storage will be created
  # azurerm_storage_account.main will be created
  # azurerm_storage_container.this["masks"] will be created
  # azurerm_storage_container.this["models"] will be created
  # azurerm_storage_container.this["raw-images"] will be created
  # azurerm_storage_container.this["work"] will be created
  # azurerm_storage_container_immutability_policy.models will be created
  # azurerm_storage_management_policy.retention will be created
[...]
Plan: 8 to add, 0 to change, 0 to destroy.
```

The plan is the same as in part B, because the environment was destroyed there. GitHub shows
the three identifiers as `***`. The job `apply` is skipped in a pull request.

**The settings that the approval rests on.** They are settings of the repository, not code:

```bash
gh api repos/ItamarShalev/devops-assignment-teracyte --jq '{private, allow_merge_commit, allow_rebase_merge, allow_squash_merge}'
gh api repos/ItamarShalev/devops-assignment-teracyte/collaborators --jq '[.[] | {login, push: .permissions.push}]'
gh api repos/ItamarShalev/devops-assignment-teracyte/branches/main/protection --jq '{pull_request_required: (.required_pull_request_reviews != null), enforce_admins: .enforce_admins.enabled, force_pushes: .allow_force_pushes.enabled, deletions: .allow_deletions.enabled}'
gh api repos/ItamarShalev/devops-assignment-teracyte/environments/production --jq '{name, protected_branches: .deployment_branch_policy.protected_branches}'
gh secret list --json name --jq '[.[].name]'
gh variable list --json name --jq '[.[].name]'
```

```text
{"allow_merge_commit":false,"allow_rebase_merge":true,"allow_squash_merge":true,"private":true}
[{"login":"ItamarShalev","push":true}]
{"deletions":false,"enforce_admins":true,"force_pushes":false,"pull_request_required":true}
{"name":"production","protected_branches":true}
["AZURE_CLIENT_ID","AZURE_SUBSCRIPTION_ID","AZURE_TENANT_ID"]
["TFSTATE_RESOURCE_GROUP","TFSTATE_STORAGE_ACCOUNT"]
```

**After the review: the plan signs in as an identity that can only read.** The review of
this pull request found that the plan ran with the identity that can change the subscription.
A second identity was created for it, and the first one no longer trusts a pull request.
What each identity may do, and for which job Azure trusts it:

```bash
az role assignment list --assignee <principal of id-github-terraform-plan> --all --query '[].roleDefinitionName' --output tsv
az role assignment list --assignee <principal of id-github-terraform> --all --query '[].roleDefinitionName' --output tsv
az identity federated-credential list --identity-name id-github-terraform-plan --resource-group rg-terraform-state --query '[].subject' --output tsv
az identity federated-credential list --identity-name id-github-terraform --resource-group rg-terraform-state --query '[].subject' --output tsv
```

```text
Reader
Storage Blob Data Reader
Contributor
Storage Blob Data Contributor
<repository>:pull_request
<repository>:environment:production
```

In the last two lines the start of each subject, the repository with its ids, is replaced
with `<repository>`. The repository now has four secrets: the three above and
`AZURE_PLAN_CLIENT_ID`.

The plan with the read-only identity, [run 46573417628](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46573417628):

```bash
gh run view 46573417628 --json conclusion,jobs --jq '"\(.conclusion) | " + ([.jobs[] | "\(.name): \(.conclusion)"] | join(", "))'
```

```text
success | plan: success, apply: skipped
```

```text
[...]
Successfully configured the backend "azurerm"! Terraform will automatically
[...]
Plan: 8 to add, 0 to change, 0 to destroy.
```

**The setup commands.** The commands in `infra/README.md` were run as they are written, on a
throwaway resource group, with a trust subject that no job can match and without the role
that can change the subscription. Each ran through a small wrapper that prints `OK` when
the command exits with 0. The group was deleted after it.

```text
OK   group create
OK   storage account create
OK   container create
OK   state id read
OK   role for me on state
OK   prefix read
OK   plan identity create
OK   plan federated credential
OK   plan role Reader
OK   plan role state reader
OK   apply identity create
OK   apply federated credential
OK   apply role state contributor
OK   client id read
OK   tenant id read
OK   environment PUT (same settings as now)
```

### Part D: the merge applies, and the laptop cleans up (optional)

Pull request 21 was merged with a rebase. The push to `main` started the job `apply`, in the
environment `production`, with the identity that may change things:

```bash
gh run view 46574011851 --json conclusion,jobs --jq '"\(.conclusion) | " + ([.jobs[] | "\(.name): \(.conclusion)"] | join(", "))'
```

```text
success | apply: success, plan: skipped
```

From the log of the job, [run 46574011851](https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46574011851).
GitHub shows the subscription id as `***`:

```text
azurerm_resource_group.storage: Creation complete after 24s [id=/subscriptions/***/resourceGroups/rg-cellanalysis7c3dba01]
azurerm_storage_account.main: Creation complete after 27s [id=/subscriptions/***/resourceGroups/rg-cellanalysis7c3dba01/providers/Microsoft.Storage/storageAccounts/cellanalysis7c3dba01]
[...]
Apply complete! Resources: 8 added, 0 changed, 0 destroyed.
```

Read back from Azure after the run:

```bash
az storage container-rm list --storage-account cellanalysis7c3dba01 --resource-group rg-cellanalysis7c3dba01 --output table --query '[].{name:name, publicAccess:publicAccess, hasImmutabilityPolicy:hasImmutabilityPolicy}'
az storage account management-policy show --account-name cellanalysis7c3dba01 --resource-group rg-cellanalysis7c3dba01 --output tsv --query 'policy.rules[].name'
```

```text
Name        PublicAccess    HasImmutabilityPolicy
----------  --------------  -----------------------
masks       None            False
models      None            True
raw-images  None            False
work        None            False
raw-images-cool-then-delete
masks-delete
```

**The laptop sees what the CI job created.** Nothing was created from this machine since the
cleanup of part B. The list comes from the shared state:

```bash
terraform state list
```

```text
azurerm_resource_group.storage
azurerm_storage_account.main
azurerm_storage_container.this["masks"]
azurerm_storage_container.this["models"]
azurerm_storage_container.this["raw-images"]
azurerm_storage_container.this["work"]
azurerm_storage_container_immutability_policy.models
azurerm_storage_management_policy.retention
```

**Cleanup from the laptop, of what CI created:**

```bash
terraform destroy -input=false -auto-approve -no-color -lock-timeout=5m
```

```text
[...]
azurerm_storage_management_policy.retention: Destruction complete after 3s
azurerm_storage_container_immutability_policy.models: Destruction complete after 4s
azurerm_storage_container.this["work"]: Destruction complete after 1s
azurerm_storage_container.this["raw-images"]: Destruction complete after 1s
azurerm_storage_container.this["masks"]: Destruction complete after 2s
azurerm_storage_container.this["models"]: Destruction complete after 3s
azurerm_storage_account.main: Destruction complete after 4s
[...]
azurerm_resource_group.storage: Destruction complete after 30s

Destroy complete! Resources: 8 destroyed.
```

```bash
az group exists --name rg-cellanalysis7c3dba01
terraform state list | wc -l
```

```text
false
0
```

Nothing of the storage is left in Azure. The retention policy was removed first, as the
decisions file says: the lock on the models does not stop a cleanup.

Not shown anywhere in this stage: a lifecycle rule acting on a file. No file was stored, and
a rule needs days to act.

## Optional task: failure recovery

Date: 2026-12-01. Machine: WSL 2, the services of `make up` running. One command runs the
whole demonstration, and it exits with 0 only when every line is `PASS`:

```bash
make recover
```

```text
docker build --target runtime --tag teracyte-runtime .
[...]
docker compose run --rm analysis python -m tests.recovery_demo
[...]

=== Boundary A: killed between PostgreSQL and MongoDB (recovery-a-20261201T043803) ===

A1. The failure
PASS  the run failed: exit code 1

A2. The state it left
PASS  PostgreSQL has the rows: 5 rows
PASS  MongoDB does not claim completion: found {'status': 'PENDING', 'result_count': None, 'completed_at': None}
PASS  all saved outputs are valid: 5 of 5

A3. The retry: only the database step, with the five saved outputs
PASS  the retry passed: 1.3 seconds

A4. The final verification
PASS  no duplicate rows: 5 rows
PASS  PostgreSQL rows: found ['image-001', 'image-002', 'image-003', 'image-004', 'image-005']
PASS  model digest: expected 70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f, found ['70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f']
PASS  metric values: foreground_fraction in 0..1, mean_intensity in 0..255
PASS  MongoDB status: found COMPLETED
PASS  MongoDB result_count: found 5

A5. The plain retry: the whole analysis again, every image computed again
PASS  the full run passed: 12.7 seconds
PASS  no duplicate rows: 5 rows
PASS  PostgreSQL rows: found ['image-001', 'image-002', 'image-003', 'image-004', 'image-005']
PASS  model digest: expected 70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f, found ['70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f']
PASS  metric values: foreground_fraction in 0..1, mean_intensity in 0..255
PASS  MongoDB status: found COMPLETED
PASS  MongoDB result_count: found 5

=== Boundary B: killed in the middle of the analysis (recovery-b-20261201T043803) ===

B1. The failure
PASS  the run failed: exit code 1

B2. The state it left
PASS  PostgreSQL has no rows: 0 rows
PASS  MongoDB is PENDING: {'status': 'PENDING', 'result_count': None, 'completed_at': None}
PASS  two outputs are complete: ['image-001', 'image-002']

B3. The database step alone must refuse: results are missing
PASS  the step failed: exit code 1
PASS  nothing was written: 0 rows, status PENDING

B4. The retry: the runner with --resume
PASS  the retry passed: 9.5 seconds
PASS  it kept the two valid outputs: ['image-001', 'image-002']

B5. The final verification
PASS  no duplicate rows: 5 rows
PASS  PostgreSQL rows: found ['image-001', 'image-002', 'image-003', 'image-004', 'image-005']
PASS  model digest: expected 70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f, found ['70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f']
PASS  metric values: foreground_fraction in 0..1, mean_intensity in 0..255
PASS  MongoDB status: found COMPLETED
PASS  MongoDB result_count: found 5

PASS  all 17 steps
```

The lines of the Docker build and of the containers are cut. Nothing else is.

**Boundary A** is the gap between the two databases:

- **A1** is the interruption: the database step gets `SIGKILL` after its PostgreSQL rows are
  committed and before MongoDB is updated. The runner sees a failed step and exits with 1.
- **A2** is the state in between: five rows exist, and the experiment is still `PENDING` with
  no completion time and no count. Nothing claims that the experiment finished.
- **A3** retries only the failed step, with the five saved outputs, in 1.3 seconds.
- **A5** is the plain retry, every image computed again: 12.7 seconds, and still five rows.

**Boundary B** is a kill in the middle of the analysis:

- **B1** kills the inference step of the third image as it starts.
- **B2** is the state: no rows, `PENDING`, and two complete outputs.
- **B3** shows that the database step refuses to run on partial results, and writes nothing.
- **B4** is the retry with `--resume`: the runner keeps the two valid outputs and computes the
  other three, 9.5 seconds in place of 12.7.

**The same command in CI.** Dev's workflow runs `make recover` on a clean runner, after the
verifier:

```bash
gh run view 46580371463 --json jobs --jq '.jobs[] | select(.name=="app") | .steps[] | select(.name | test("interrupted|Verify one experiment")) | "\(.name): \(.conclusion)"'
```

```text
Verify one experiment in both databases: success
Prove that an interrupted analysis can be retried safely: success
```

The run: https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46580371463

The rule that decides whether an output may be kept, and the check that one experiment has
one model, have their own unit tests in `tests/test_resume.py`. They run with Dev's tests:

```bash
make test-dev
```

```text
[...]
docker run --rm teracyte-runtime python -m pytest -q -p no:cacheprovider \
	tests/test_starter.py tests/test_aggregation.py tests/test_resume.py
............                                                             [100%]
12 passed in 0.70s
```

The verifier after this change is in the final checks, at the end of this file.

## Optional task: isolated development on shared infrastructure

Date: 2026-12-01. Machine: WSL 2. One set of services from `make up`: one PostgreSQL, one
MongoDB, one data volume. Two people use it at the same time. Each has a login name, here
given by hand as `OWNER`, and each chose an experiment id and a model.

**Two analyses at the same moment, on the same databases.** Developer A uses the fixture
model, developer B the published version `v2`:

```bash
( make analysis EXPERIMENT=iso-demo-a OWNER=dana > data/iso-a.txt 2>&1; echo "exit code: $?" >> data/iso-a.txt ) &
( make analysis EXPERIMENT=iso-demo-b OWNER=noam MODEL=v2 > data/iso-b.txt 2>&1; echo "exit code: $?" >> data/iso-b.txt ) &
wait
tail -n 2 data/iso-a.txt data/iso-b.txt
```

```text
==> data/iso-a.txt <==
{"experiment_id": "iso-demo-a", "image_count": 5, "status": "COMPLETED"}
exit code: 0

==> data/iso-b.txt <==
{"experiment_id": "iso-demo-b", "image_count": 5, "status": "COMPLETED"}
exit code: 0
```

**Developer B tries the experiment id of developer A:**

```bash
make analysis EXPERIMENT=iso-demo-a OWNER=noam MODEL=v2; echo "exit code: $?"
```

```text
docker build --target runtime --tag teracyte-runtime .
[...]
docker compose run --rm analysis python -m scripts.run_local --experiment-id iso-demo-a --owner noam \
	--model v2
[...]
experiment iso-demo-a belongs to dana, and this run is by noam: choose another experiment id
make: *** [Makefile:154: analysis] Error 1
exit code: 2
```

The run stopped at its first step, before any output of the experiment or any row was written.

**The same id without `make`.** The container has its own user, so it is another owner too:

```bash
docker compose run --rm analysis python -m scripts.run_local --experiment-id iso-demo-a; echo "exit code: $?"
```

```text
[...]
experiment iso-demo-a belongs to dana, and this run is by app: choose another experiment id
exit code: 1
```

**The records stay apart, and A's results are still A's.** The model digest of `iso-demo-a`
is still the fixture's, after the two refused attempts:

```bash
docker compose exec -T postgres psql -U starter -d experiments -c "SELECT experiment_id, count(*) AS images, left(min(model_sha256), 12) AS model FROM image_metrics WHERE experiment_id LIKE 'iso-demo-%' GROUP BY experiment_id ORDER BY experiment_id"
```

```text
 experiment_id | images |    model     
---------------+--------+--------------
 iso-demo-a    |      5 | 70b292c8f995
 iso-demo-b    |      5 | 40bfe02753cb
(2 rows)
```

```bash
docker compose exec -T mongo mongosh --quiet experiments --eval 'db.experiments.find({_id: /^iso-demo-/}, {owner: 1, status: 1, result_count: 1}).sort({_id: 1}).forEach(d => print(JSON.stringify(d)))'
```

```text
{"_id":"iso-demo-a","owner":"dana","status":"COMPLETED","result_count":5}
{"_id":"iso-demo-b","owner":"noam","status":"COMPLETED","result_count":5}
```

**The files stay apart,** each under the id of its experiment:

```bash
docker compose exec -T worker sh -c 'ls -d data/work/iso-demo-* data/objects/masks/iso-demo-*'
```

```text
data/objects/masks/iso-demo-a
data/objects/masks/iso-demo-b
data/work/iso-demo-a
data/work/iso-demo-b
```

Not shown here, because it is design only: namespaces, quotas and expiry in a cluster. They
are in the decisions file.

## Final checks from a fresh clone

Date: 2026-12-01. Machine: WSL 2. A fresh clone of this repository at commit `b1f4a51` of its
branch, before the merge (a rebase merge gives the same change another hash on `main`), in a
new folder, so a new Compose project with empty volumes. The services of the working folder
were stopped first, because both use the same ports. Each command was run once, in this
order, and `exit code` is printed after it. Long outputs show their last lines.
For `verify-fail` and `verify-timeout` the first `exit code` line is the verifier's own, 1 and 3,
which is what each target expects; the second is the target's.

```bash
make up; echo "exit code: $?"
```

```text
[...]
 Container devops-assignment-teracyte-clean-postgres-1 Healthy
 Container devops-assignment-teracyte-clean-mongo-1 Healthy
 Container devops-assignment-teracyte-clean-redis-1 Healthy
 Container devops-assignment-teracyte-clean-api-1 Healthy
 Container devops-assignment-teracyte-clean-worker-1 Healthy
exit code: 0
```

```bash
make fixtures; echo "exit code: $?"
```

```text
[...]
{"image_ids": ["image-001", "image-002", "image-003", "image-004", "image-005"], "model_path": "data/model/model.weights", "width": 3072, "height": 2048}
exit code: 0
```

```bash
make analysis; echo "exit code: $?"
```

```text
[...]
{"experiment_id": "demo-local", "image_count": 5, "status": "COMPLETED"}
exit code: 0
```

```bash
make smoke; echo "exit code: $?"
```

```text
[...]
docker compose exec -T worker test -s data/objects/reports/demo-local.json
docker compose logs --tail 3 worker
worker-1  | [2026-12-01 06:13:52,073: INFO/MainProcess] celery@2c23c8af132b ready.
worker-1  | [2026-12-01 06:14:18,725: INFO/MainProcess] Task exports.write_report[9d3f96c4-c934-41e7-8aa8-70565c7ee4df] received
worker-1  | [2026-12-01 06:14:18,756: INFO/ForkPoolWorker-1] Task exports.write_report[9d3f96c4-c934-41e7-8aa8-70565c7ee4df] succeeded in 0.029882543996791355s: 'data/objects/reports/demo-local.json'
exit code: 0
```

```bash
make verify; echo "exit code: $?"
```

```text
[...]
{"experiment_id": "verify-20261201-061421-d871", "written": 5}
{"experiment_id": "verify-20261201-061421-d871", "image_count": 5, "status": "COMPLETED"}
PASS  analysis time: 12.3 s, the limit is 180 s
PASS  PostgreSQL rows: found ['image-001', 'image-002', 'image-003', 'image-004', 'image-005']
PASS  model digest: expected 70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f, found ['70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f']
PASS  metric values: foreground_fraction in 0..1, mean_intensity in 0..255
PASS  MongoDB status: found COMPLETED
PASS  MongoDB result_count: found 5
exit code: 0
```

```bash
make verify-fail; echo "exit code: $?"
```

```text
[...]
exit code: 1
exit code: 0
```

```bash
make verify-timeout; echo "exit code: $?"
```

```text
[...]
exit code: 3
exit code: 0
```

```bash
make recover; echo "exit code: $?"
```

```text
[...]
PASS  all 17 steps
exit code: 0
```

```bash
make test; echo "exit code: $?"
```

```text
[...]
	tests/test_starter.py tests/test_aggregation.py tests/test_resume.py
..........                                                               [100%]
10 passed in 0.72s
docker build --target train --tag teracyte-train .
[...]
docker run --rm teracyte-train python -m pytest -q -p no:cacheprovider tests/test_model_lifecycle.py
...                                                                      [100%]
3 passed in 0.28s
exit code: 0
```

```bash
make tf-check; echo "exit code: $?"
```

```text
[...]
Success! The configuration is valid.
[...]
exit code: 0
```

```bash
make tf-lint; echo "exit code: $?"
```

```text
[...]
docker run --rm --volume "/home/tester/workspace/devops-assignment-teracyte-clean/infra":/data:ro teracyte-tflint
exit code: 0
```

**A name cannot carry a command.** Make syntax in a setting stops make itself, and the text is
never run: the word RAN is not printed. Shell characters are refused by the name check.

```bash
make -n train RUN='$(shell echo RAN >&2)'; echo "exit code: $?"
```

```text
Makefile:10: *** RUN must not contain "$".  Stop.
exit code: 2
```

```bash
make check-names VERSION='a;id'; echo "exit code: $?"
```

```text
invalid VERSION: use only letters, digits, dot, dash and underscore
make: *** [Makefile:51: check-names] Error 1
exit code: 2
```

**A published model cannot be replaced.** The repository setting, and the release that
production uses:

```bash
gh api repos/ItamarShalev/devops-assignment-teracyte/immutable-releases
gh api repos/ItamarShalev/devops-assignment-teracyte/releases/latest --jq '{tag_name, immutable, prerelease}'
```

```text
{"enabled":true,"enforced_by_owner":false}
{"immutable":true,"prerelease":false,"tag_name":"model-v2"}
```

The check ended with the shutdown:

```bash
make down; echo "exit code: $?"
```

```text
[...]
 Container devops-assignment-teracyte-clean-postgres-1 Removed
 Network devops-assignment-teracyte-clean_default Removing
 Network devops-assignment-teracyte-clean_default Removed
exit code: 0
```

Not run in this check: `make help` and `make help-all`, which only print the list of
commands; and `make download` and `make verify MODEL=production`, which need the shared
model store. Dev's workflow runs these two on every pull request that changes its paths.

Two unit tests were added after this run, so `make test` shows 10 passed here. The run of
`make test-dev` in the failure recovery part above is the later one, with 12.
