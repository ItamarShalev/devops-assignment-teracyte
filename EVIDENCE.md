# Evidence

Real commands and their real output, in the order they were run.
Nothing is edited. Where a long output is shortened, the place is marked with `[...]`.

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

Date: 2026-11-30. Machine: WSL 2. A fresh clone of this repository at commit `eba9a6b`, in an empty folder,
with a new Compose project and an empty data volume. Lines that only report container state are cut and
marked with `[...]`.

### Build and start the services

```bash
make up
```

```text
docker compose up --detach --build --wait
[...]
 Container rehearsal-postgres-1 Healthy
 Container rehearsal-worker-1 Started
 Container rehearsal-mongo-1 Healthy
 Container rehearsal-api-1 Started
 Container rehearsal-mongo-1 Healthy
 Container rehearsal-redis-1 Healthy
 Container rehearsal-postgres-1 Healthy
 Container rehearsal-api-1 Healthy
 Container rehearsal-worker-1 Healthy
```

The build log is cut. On this machine every image layer came from the Docker build cache of earlier builds,
so this run does not show a cold build time. Compose started the API and the worker only after the three
supporting services were `Healthy`, and `--wait` returned when all five were.

```bash
docker compose ps --format 'table {{.Service}}\t{{.Status}}'
```

```text
SERVICE    STATUS
api        Up 28 seconds (healthy)
mongo      Up 31 seconds (healthy)
postgres   Up 31 seconds (healthy)
redis      Up 32 seconds (healthy)
worker     Up 29 seconds (healthy)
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

The fixtures are generated inside a container. `model_path` is relative to `/app`, the working directory
of the image, so it points into the mounted data volume and not to a folder of the host.

### One analysis run

```bash
make analysis
```

```text
docker compose run --rm analysis python -m scripts.run_local --experiment-id demo-local
[...]
{"experiment_id": "demo-local", "image_id": "image-001", "mask_path": "/app/data/objects/masks/demo-local/image-001.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156788, "duration_seconds": 0.524}
{"experiment_id": "demo-local", "image_id": "image-001", "foreground_fraction": 0.501758, "mean_intensity": 191.511, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.17}
{"experiment_id": "demo-local", "image_id": "image-002", "mask_path": "/app/data/objects/masks/demo-local/image-002.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156781, "duration_seconds": 0.499}
{"experiment_id": "demo-local", "image_id": "image-002", "foreground_fraction": 0.501757, "mean_intensity": 191.519, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.222}
{"experiment_id": "demo-local", "image_id": "image-003", "mask_path": "/app/data/objects/masks/demo-local/image-003.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156823, "duration_seconds": 0.535}
{"experiment_id": "demo-local", "image_id": "image-003", "foreground_fraction": 0.501764, "mean_intensity": 191.473, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.194}
{"experiment_id": "demo-local", "image_id": "image-004", "mask_path": "/app/data/objects/masks/demo-local/image-004.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3157034, "duration_seconds": 0.471}
{"experiment_id": "demo-local", "image_id": "image-004", "foreground_fraction": 0.501797, "mean_intensity": 191.5, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.22}
{"experiment_id": "demo-local", "image_id": "image-005", "mask_path": "/app/data/objects/masks/demo-local/image-005.png", "threshold": 127, "width": 3072, "height": 2048, "foreground_pixels": 3156496, "duration_seconds": 0.497}
{"experiment_id": "demo-local", "image_id": "image-005", "foreground_fraction": 0.501712, "mean_intensity": 191.498, "model_sha256": "70b292c8f995c6aa958263c61bbfd4a96a3334466f78b158f7f5015035cbf95f", "duration_seconds": 0.172}
{"experiment_id": "demo-local", "written": 5}
{"experiment_id": "demo-local", "image_count": 5, "status": "COMPLETED"}
```

Five images were processed and the experiment ended as `COMPLETED`. `mask_path` is now under `/app/data`,
the mounted data volume, where Stage 0 showed a path of the host.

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
{"task_id":"d225c751-c6da-4d68-97a7-04edcdd3e674","status":"QUEUED"}
# Poll for the report, up to 30 seconds.
for attempt in $(seq 1 30); do \
	docker compose exec -T worker test -s data/objects/reports/demo-local.json && break; \
	sleep 1; \
done
docker compose exec -T worker test -s data/objects/reports/demo-local.json
docker compose logs --tail 3 worker
worker-1  | [2026-11-30 12:39:49,090: INFO/MainProcess] celery@15791a56083b ready.
worker-1  | [2026-11-30 12:40:12,793: INFO/MainProcess] Task exports.write_report[d225c751-c6da-4d68-97a7-04edcdd3e674] received
worker-1  | [2026-11-30 12:40:12,822: INFO/ForkPoolWorker-15] Task exports.write_report[d225c751-c6da-4d68-97a7-04edcdd3e674] succeeded in 0.028166943000087485s: 'data/objects/reports/demo-local.json'
```

The first response is shortened: the same structure repeats for `image-002` to `image-005`.
The task id that the API returned, `d225c751-c6da-4d68-97a7-04edcdd3e674`, is the one the worker's log
reports as succeeded, with the report file it wrote. The report was deleted before the export was queued,
so the file found afterwards was written by this export. This closes the gap noted at the end of Stage 0.

### The container does not run as root

```bash
docker compose run --rm analysis id
```

```text
[...]
uid=10001(app) gid=10001(app) groups=10001(app)
```

### A failing analysis gives a nonzero exit code

This was run after the shutdown shown below: the services were started again with `make up`, one input
image was deleted from the data volume, and the analysis was run under a new experiment id.

```bash
docker compose run --rm analysis rm data/objects/raw/image-003.png
```

```bash
make analysis EXPERIMENT=fail-demo; echo "exit code: $?"
```

```text
docker compose run --rm analysis python -m scripts.run_local --experiment-id fail-demo
[...]
FileNotFoundError: [Errno 2] No such file or directory: '/app/data/objects/raw/image-003.png'
[...]
make: *** [Makefile:48: analysis] Error 1
exit code: 2
```

The traceback is cut. The runner stopped at the first failing step and returned 1; `make` reports that as
`Error 1` and itself exits with 2. Both are nonzero, so a script or a CI step that runs the analysis stops here.

### Shutdown

```bash
make down
```

```text
docker compose --profile jobs down
[...]
 Container rehearsal-postgres-1 Removing
 Container rehearsal-postgres-1 Removed
 Network rehearsal_default Removing
 Network rehearsal_default Removed
```

### The same commands in CI

The Dev workflow runs `make test-dev`, `make up`, `make fixtures`, `make analysis` and `make smoke` on a
GitHub-hosted runner, and uploads the service logs as an artifact.

- Pull request run, Dev workflow: https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46419108229
- Pull request run, Data/ML workflow: https://github.com/ItamarShalev/devops-assignment-teracyte/actions/runs/46419108397
