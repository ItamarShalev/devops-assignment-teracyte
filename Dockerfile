# One image definition for both teams.
# Dev builds the target "runtime", Data/ML builds the target "train".

# Both base images are pinned by digest: a tag can be moved to other content, a digest cannot.
# The tag stays in the line for the reader. Dependabot updates tag and digest together.

# uv is only the installer. It is copied in as one binary from its official image.
FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv

# --- base: Python, the libraries, a non-root user. Shared by both targets. ---
FROM python:3.14-slim@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 AS base
COPY --from=uv /uv /usr/local/bin/uv


WORKDIR /app

# PYTHONUNBUFFERED: print log lines at once, so "docker logs" shows them as they happen
#   and nothing is lost if the container is killed.
# PYTHONDONTWRITEBYTECODE: do not write .pyc cache files. The container runs as a
#   non-root user that cannot write next to the code, and the files would only grow the image.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1


# Only the requirement files first: this layer is rebuilt when a library changes,
# not every time the code changes.
COPY requirements-local.txt ./
COPY services/api/requirements.txt services/api/
COPY pipelines/steps/preprocess/requirements.txt pipelines/steps/preprocess/
COPY pipelines/steps/ml_infer/requirements.txt pipelines/steps/ml_infer/
COPY pipelines/steps/db_update/requirements.txt pipelines/steps/db_update/

# The download cache stays on the build machine between builds and never enters the image.
RUN --mount=type=cache,target=/root/.cache/uv \
    UV_LINK_MODE=copy uv pip install --system -r requirements-local.txt

# Not root. The two mount points belong to this user, so a new volume gets the right owner.
RUN useradd --uid 10001 --create-home app \
 && mkdir -p /app/data /model-store \
 && chown app:app /app/data /model-store
USER app


# --- runtime: Dev's image. The API, the worker, the analysis steps and the runner. ---
FROM base AS runtime
COPY services/ services/
COPY pipelines/ pipelines/
COPY scripts/ scripts/
COPY tests/ tests/
# Default command: one analysis run. Compose gives the API and the worker their own commands.
CMD ["python", "-m", "scripts.run_local"]

# --- train: Data/ML's image. The training example only, no API code. ---
FROM base AS train
COPY examples/ examples/
COPY tests/test_model_lifecycle.py tests/
# Default command: train and evaluate, writing into the staging folder of the model store.
CMD ["python", "-m", "examples.model_lifecycle.train", "--output-dir", "/model-store/_staging"]
