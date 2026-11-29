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
